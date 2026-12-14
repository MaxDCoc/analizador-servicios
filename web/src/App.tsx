// Armazón del panel: pestañas Inicio, Deudas y Documentos, carga de archivos (arrastrando a cualquier lado),
// tema claro/oscuro y avisos cortos abajo.
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Deudas } from './Deudas'
import { type DatosInicio, Inicio } from './Inicio'
import { Logo } from './comun'
import { NOMBRE_CATEGORIA, type ResultadoCarga, URL_RESPALDO, api } from './datos'

type Vista = 'inicio' | 'deudas' | 'documentos'
const VISTAS: [Vista, string][] = [['inicio', 'Inicio'], ['deudas', 'Deudas'], ['documentos', 'Documentos']]
const ACEPTA = '.pdf,.json,.csv,.xlsx'

function vistaDeLaDireccion(): Vista {
  const v = location.hash.slice(1)
  return v === 'deudas' || v === 'documentos' ? v : 'inicio'
}

export default function App() {
  const [datos, setDatos] = useState<DatosInicio | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [vista, setVista] = useState<Vista>(vistaDeLaDireccion)
  const [desdeIzq, setDesdeIzq] = useState(false)
  const [aviso, setAviso] = useState<{ texto: string; n: number } | null>(null)
  const [resultados, setResultados] = useState<ResultadoCarga[] | null>(null)
  const [subiendo, setSubiendo] = useState(false)
  const [arrastrando, setArrastrando] = useState(false)
  const [demo, setDemo] = useState(false)
  const selector = useRef<HTMLInputElement>(null)
  const profundidad = useRef(0)

  const avisar = useCallback((texto: string) => setAviso((a) => ({ texto, n: (a?.n ?? 0) + 1 })), [])
  useEffect(() => {
    if (!aviso) return
    const t = setTimeout(() => setAviso(null), 4000)
    return () => clearTimeout(t)
  }, [aviso])

  const recargar = useCallback(async () => {
    try {
      await api.avisos().catch(() => null) // seguimiento: deudas que ya se pueden cerrar, plan atrasado
      const [servicios, meses, hallazgos, deudas, vencimientos] = await Promise.all([
        api.servicios(), api.meses(), api.hallazgos(), api.deudas(), api.vencimientos(15),
      ])
      const historiales = Object.fromEntries(
        await Promise.all(servicios.map(async (s) => [s.id, await api.historial(s.id)] as const)),
      )
      setDatos({ servicios, meses, hallazgos, historiales, deudas: deudas.deudas, progreso: deudas.progreso, vencimientos })
      setError(null)
    } catch (e) {
      setError(`No pude leer tus datos. ¿Está corriendo analizador-servicios-web? (${(e as Error).message})`)
    }
  }, [])
  useEffect(() => { recargar() }, [recargar])
  useEffect(() => { api.modo().then((m) => setDemo(m.demo)).catch(() => null) }, [])

  const ir = useCallback((v: Vista) => {
    const actual = VISTAS.findIndex(([x]) => x === vista), nueva = VISTAS.findIndex(([x]) => x === v)
    setDesdeIzq(nueva < actual)
    setVista(v)
    history.replaceState(null, '', v === 'inicio' ? location.pathname : `#${v}`)
    window.scrollTo({ top: 0 })
  }, [vista])

  async function subir(archivos: File[]) {
    if (!archivos.length) return
    setSubiendo(true)
    setResultados(null)
    if (vista !== 'documentos') ir('documentos')
    try {
      const r = await api.subir(archivos)
      setResultados(r)
      const cargados = r.filter((x) => x.estado === 'cargado').length
      avisar(cargados ? `Leí ${cargados} ${cargados === 1 ? 'documento' : 'documentos'}.` : 'No había nada nuevo para leer.')
      await recargar()
    } catch (e) {
      avisar(`No se pudieron cargar: ${(e as Error).message}`)
    } finally {
      setSubiendo(false)
    }
  }

  const conArchivos = (e: React.DragEvent) => e.dataTransfer.types.includes('Files')
  const pendientes = datos?.hallazgos.filter((h) => h.estado === 'nuevo').length ?? 0
  const vacio = datos && !datos.meses.length && !datos.deudas.length && !datos.servicios.length

  return (
    <div
      onDragEnter={(e) => { if (conArchivos(e)) { profundidad.current++; setArrastrando(true) } }}
      onDragLeave={() => { if (--profundidad.current <= 0) { profundidad.current = 0; setArrastrando(false) } }}
      onDragOver={(e) => { if (conArchivos(e)) e.preventDefault() }}
      onDrop={(e) => { e.preventDefault(); profundidad.current = 0; setArrastrando(false); subir([...e.dataTransfer.files]) }}
    >
      <a className="saltar" href="#contenido">Ir al contenido</a>
      <header className="barra">
        {demo && (
          <p className="franja-demo" role="status">
            Estás viendo datos inventados. Para usar los tuyos, cerralo y abrilo sin --demo.
          </p>
        )}
        <div className="barra-in">
          <p className="marca"><b>$</b><span>Cuentas claras</span></p>
          <nav className="pestanas" aria-label="Secciones">
            {VISTAS.map(([v, nombre]) => (
              <button key={v} aria-current={vista === v ? 'page' : undefined} onClick={() => ir(v)}>
                {nombre}
                {v === 'inicio' && pendientes > 0 && <span className="cuenta" aria-label={`${pendientes} para revisar`}>{pendientes}</span>}
              </button>
            ))}
          </nav>
          <div className="barra-fin">
            <button className="boton ocultable" onClick={() => selector.current?.click()}>Subir resumen</button>
            <Tema />
          </div>
        </div>
      </header>
      <input ref={selector} type="file" multiple accept={ACEPTA} hidden
        onChange={(e) => { subir([...(e.target.files ?? [])]); e.target.value = '' }} />

      <main className="hoja" id="contenido">
        {error && <p className="aviso-error" role="alert">{error}</p>}
        {!datos && !error && <Esqueleto />}
        {datos && (
          <div key={vista} className={`vista${desdeIzq ? ' desde-izq' : ''}`}>
            {vista === 'inicio' && (vacio
              ? <Bienvenida onElegir={() => selector.current?.click()} irADeudas={() => ir('deudas')} />
              : <Inicio datos={datos} onCambio={recargar} irADeudas={() => ir('deudas')} />)}
            {vista === 'deudas' && <Deudas deudas={datos.deudas} onCambio={recargar} avisar={avisar} />}
            {vista === 'documentos' && (
              <Documentos datos={datos} subiendo={subiendo} resultados={resultados} onElegir={() => selector.current?.click()}
                avisar={avisar} onCambio={recargar} />
            )}
          </div>
        )}
      </main>

      <div className={`capa-soltar${arrastrando ? ' visible' : ''}`} aria-hidden="true"><p>Soltá para leerlos</p></div>
      {aviso && <div key={aviso.n} className="aviso-flotante" role="status">{aviso.texto}</div>}
    </div>
  )
}

function Esqueleto() {
  return (
    <div className="inicio" aria-busy="true" aria-label="Cargando">
      <div className="col">
        <div className="esqueleto" style={{ height: 150 }} />
        <div className="esqueleto" style={{ height: 220 }} />
      </div>
      <div className="col">
        <div className="esqueleto" style={{ height: 180 }} />
        <div className="esqueleto" style={{ height: 200 }} />
      </div>
    </div>
  )
}

function Bienvenida({ onElegir, irADeudas }: { onElegir: () => void; irADeudas: () => void }) {
  return (
    <section className="bienvenida">
      <h1>Arrastrá acá tus boletas y resúmenes</h1>
      <p className="gris">
        Leo boletas de SECHEEP y Aguas de Corrientes, y resúmenes de Mercado Pago, ARQ y Brubank, en PDF.
        Todo se lee en esta compu y no se manda a ningún lado.
      </p>
      <button className="boton" onClick={onElegir}>Elegir archivos</button>
      <button className="vinculo" onClick={irADeudas}>O anotá tus deudas a mano</button>
    </section>
  )
}

const ESTADO_CARGA: Record<ResultadoCarga['estado'], (r: ResultadoCarga) => string> = {
  cargado: (r) => `Leído: ${[r.facturas && `${r.facturas} ${r.facturas === 1 ? 'factura' : 'facturas'}`,
    r.pagos && `${r.pagos} ${r.pagos === 1 ? 'pago' : 'pagos'}`].filter(Boolean).join(' y ') || 'sin movimientos de servicios'}`,
  ya_cargado: () => 'Ya estaba cargado',
  sin_lector: () => 'No reconozco este documento',
  error: () => 'No se pudo leer',
}

function Documentos({ datos, subiendo, resultados, onElegir, avisar, onCambio }: {
  datos: DatosInicio; subiendo: boolean; resultados: ResultadoCarga[] | null; onElegir: () => void
  avisar: (texto: string) => void; onCambio: () => Promise<void>
}) {
  const conDatos = datos.servicios.filter((s) => s.facturas || s.pagos)
  return (
    <>
      <section className="soltar-caja">
        <h1>Arrastrá tus boletas y resúmenes</h1>
        <p className="gris">PDF de SECHEEP, Aguas de Corrientes, Mercado Pago, ARQ y Brubank. Se leen en esta compu y no se mandan a ningún lado.</p>
        <button className="boton" onClick={onElegir} disabled={subiendo}>{subiendo ? 'Leyendo…' : 'Elegir archivos'}</button>
      </section>

      {subiendo && <div className="esqueleto leidos" style={{ height: 120 }} aria-label="Leyendo los documentos" />}
      {resultados && (
        <section className="caja leidos" aria-labelledby="tit-recien" role="status">
          <div className="caja-tit"><h2 id="tit-recien">Lo que acabás de subir</h2></div>
          <ul className="informe">
            {resultados.map((r, i) => (
              <li key={i}>
                <strong>{r.ruta}</strong>
                <span className={r.estado === 'error' || r.estado === 'sin_lector' ? 'marca-error' : 'gris'} style={{ justifySelf: 'start' }}>
                  {ESTADO_CARGA[r.estado](r)}
                </span>
                {r.dudas.map((d, k) => <span key={k} className="duda">{d.motivo}</span>)}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="caja leidos" aria-labelledby="tit-leidos">
        <div className="caja-tit">
          <h2 id="tit-leidos">Ya leídos</h2>
          <span className="gris">{conDatos.length} {conDatos.length === 1 ? 'servicio' : 'servicios'}, {datos.deudas.length} {datos.deudas.length === 1 ? 'deuda' : 'deudas'}</span>
        </div>
        {conDatos.length === 0 && datos.deudas.length === 0
          ? <p className="vacio-chico">Todavía no leí nada.</p>
          : (
            <table className="tabla">
              <thead><tr><th>De</th><th className="ocultable">Qué es</th><th className="der">Facturas</th><th className="der">Pagos</th></tr></thead>
              <tbody>
                {conDatos.map((s) => (
                  <tr key={s.id}>
                    <td><div className="quien"><Logo nombre={s.proveedor} color={`var(--serie-${s.categoria})`} chico />{s.proveedor}</div></td>
                    <td className="gris ocultable">{NOMBRE_CATEGORIA[s.categoria]}</td>
                    <td className="der num">{s.facturas}</td>
                    <td className="der num">{s.pagos}</td>
                  </tr>
                ))}
                {datos.deudas.map((d) => (
                  <tr key={`d-${d.id}`}>
                    <td><div className="quien"><Logo nombre={d.nombre} chico />{d.nombre}</div></td>
                    <td className="gris ocultable">{d.origen === 'resumen' ? 'Deuda, del resumen' : 'Deuda, anotada a mano'}</td>
                    <td className="der num" colSpan={2}>{d.actualizada ? `al ${d.actualizada.split('-').reverse().join('/')}` : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </section>

      <TusDatos avisar={avisar} onCambio={onCambio} />
    </>
  )
}

function TusDatos({ avisar, onCambio }: { avisar: (texto: string) => void; onCambio: () => Promise<void> }) {
  const [elegida, setElegida] = useState<File | null>(null)
  const [restaurando, setRestaurando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const selector = useRef<HTMLInputElement>(null)
  const cancelar = useCallback(() => setElegida(null), [])

  async function restaurar() {
    if (!elegida) return
    setRestaurando(true)
    try {
      await api.restaurar(elegida)
      setElegida(null)
      setError(null)
      avisar('Listo, restauré la copia.')
      await onCambio()
    } catch (e) {
      setElegida(null)
      setError((e as Error).message)
    } finally {
      setRestaurando(false)
    }
  }

  return (
    <section className="caja leidos" aria-labelledby="tit-tus-datos">
      <div className="caja-tit"><h2 id="tit-tus-datos">Tus datos</h2></div>
      <p className="ayuda">
        Bajate una copia de todo lo que cargaste y guardala donde quieras. Si cambiás de compu o algo se rompe, la
        restaurás desde acá.
      </p>
      <div className="botones-datos">
        <a className="boton" href={URL_RESPALDO} download>Descargar una copia</a>
        <button className="boton claro" onClick={() => selector.current?.click()} disabled={restaurando}>
          {restaurando ? 'Restaurando…' : 'Restaurar una copia'}
        </button>
      </div>
      {error && <p className="marca-error error-datos" role="alert">{error}</p>}
      <input ref={selector} type="file" accept=".db" hidden
        onChange={(e) => { setError(null); setElegida(e.target.files?.[0] ?? null); e.target.value = '' }} />
      {elegida && !restaurando && (
        <Confirmar archivo={elegida.name} onSi={restaurar} onNo={cancelar} />
      )}
    </section>
  )
}

function Confirmar({ archivo, onSi, onNo }: { archivo: string; onSi: () => void; onNo: () => void }) {
  const no = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    const anterior = document.activeElement as HTMLElement | null
    no.current?.focus()
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') onNo() }
    window.addEventListener('keydown', tecla)
    return () => { window.removeEventListener('keydown', tecla); anterior?.focus() }
  }, [onNo])
  return createPortal(
    <div className="carta" onClick={onNo}>
      <div className="carta-in confirmar" role="alertdialog" aria-modal="true" aria-labelledby="tit-confirmar"
        aria-describedby="txt-confirmar" onClick={(e) => e.stopPropagation()}>
        <h2 id="tit-confirmar">¿Restaurar {archivo}?</h2>
        <p id="txt-confirmar">
          Esto reemplaza todo lo que tenés cargado por lo de la copia. Lo que tenés ahora queda guardado al lado, por
          las dudas.
        </p>
        <div className="form"><div className="pie">
          <button ref={no} className="boton claro" onClick={onNo}>Cancelar</button>
          <button className="boton" onClick={onSi}>Restaurar</button>
        </div></div>
      </div>
    </div>,
    document.body,
  )
}

function Tema() {
  const [tema, setTema] = useState<'claro' | 'oscuro'>(() => {
    const guardado = localStorage.getItem('tema')
    if (guardado === 'claro' || guardado === 'oscuro') return guardado
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'oscuro' : 'claro'
  })
  useEffect(() => {
    document.documentElement.dataset.theme = tema === 'oscuro' ? 'dark' : 'light'
    localStorage.setItem('tema', tema)
  }, [tema])
  return (
    <button className="boton claro chico" onClick={() => setTema(tema === 'oscuro' ? 'claro' : 'oscuro')}>
      {tema === 'oscuro' ? 'Tema claro' : 'Tema oscuro'}
    </button>
  )
}
