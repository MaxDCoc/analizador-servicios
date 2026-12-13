import { useCallback, useEffect, useRef, useState } from 'react'
import { Grafico } from './Grafico'
import { Hallazgos, Servicios } from './Paneles'
import {
  CATEGORIAS, type Hallazgo, type Historial, type Mes, NOMBRE_CATEGORIA, type ResultadoCarga, type Servicio,
  api, conSigno, nombreMes, pesos,
} from './datos'

interface Estado {
  servicios: Servicio[]
  meses: Mes[]
  hallazgos: Hallazgo[]
  historiales: Record<number, Historial>
}

const ACEPTA = '.pdf,.json,.csv,.xlsx'

export default function App() {
  const [datos, setDatos] = useState<Estado | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [elegido, setElegido] = useState<string | null>(null)

  const recargar = useCallback(async () => {
    try {
      const [servicios, meses, hallazgos] = await Promise.all([api.servicios(), api.meses(), api.hallazgos()])
      const historiales = Object.fromEntries(
        await Promise.all(servicios.map(async (s) => [s.id, await api.historial(s.id)] as const)),
      )
      setDatos({ servicios, meses, hallazgos, historiales })
      setError(null)
    } catch (e) {
      setError(`No pude leer tus datos. ¿Está corriendo analizador-servicios-web? (${(e as Error).message})`)
    }
  }, [])

  useEffect(() => { recargar() }, [recargar])

  const mes = datos?.meses.find((m) => m.mes === elegido) ?? datos?.meses.at(-1)

  return (
    <Carga onCargado={recargar}>
      {(abrirSelector) => (
        <>
          <header className="barra">
            <p className="marca">Tus servicios</p>
            <div className="barra-acciones">
              <button onClick={abrirSelector}>Cargar documentos</button>
              <Tema />
            </div>
          </header>
          <main>
            {error && <p className="aviso-error" role="alert">{error}</p>}
            {!datos && !error && <p className="bajada">Cargando…</p>}
            {datos && !mes && <Vacio onElegir={abrirSelector} />}
            {datos && mes && (
              <>
                <Portada meses={datos.meses} mes={mes} />
                <Grafico meses={datos.meses} elegido={mes.mes} onElegir={setElegido} />
                <div className="columnas">
                  <Hallazgos hallazgos={datos.hallazgos} onCambio={recargar} />
                  <Servicios servicios={datos.servicios} historiales={datos.historiales} />
                </div>
              </>
            )}
          </main>
        </>
      )}
    </Carga>
  )
}

// ------------------------------------------------------------------ portada

// Cuenta hasta el número nuevo; con movimiento reducido salta directo.
function useCifraAnimada(destino: number) {
  const [valor, setValor] = useState(destino)
  const desde = useRef(destino)
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      desde.current = destino
      setValor(destino)
      return
    }
    const inicio = performance.now(), origen = desde.current
    let cuadro = 0
    const paso = (t: number) => {
      const k = Math.min(1, (t - inicio) / 650)
      const v = origen + (destino - origen) * (1 - (1 - k) ** 3)
      desde.current = v
      setValor(v)
      if (k < 1) cuadro = requestAnimationFrame(paso)
    }
    cuadro = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(cuadro)
  }, [destino])
  return valor
}

function Portada({ meses, mes }: { meses: Mes[]; mes: Mes }) {
  const total = Number(mes.total)
  const cifra = useCifraAnimada(total)
  const i = meses.indexOf(mes)
  const anterior = i > 0 ? meses[i - 1] : null

  let frase: string
  if (!anterior) {
    frase = 'Es el primer mes con datos: con el próximo ya hay contra qué comparar.'
  } else {
    const previo = Number(anterior.total)
    const pct = previo ? Math.round(((total - previo) / previo) * 100) : null
    const cambios = CATEGORIAS
      .map((c) => ({ c, d: Number(mes.por_categoria[c] ?? 0) - Number(anterior.por_categoria[c] ?? 0) }))
      .filter((x) => x.d !== 0)
      .sort((a, b) => Math.abs(b.d) - Math.abs(a.d))
      .slice(0, 2)
    const comparacion = pct === null || pct === 0
      ? `Igual que en ${nombreMes(anterior.mes)}`
      : `${Math.abs(pct)}% ${pct > 0 ? 'más' : 'menos'} que en ${nombreMes(anterior.mes)} (${pesos(previo)})`
    const motivo = cambios.length
      ? `. Lo que más movió el total: ${cambios.map((x) => `${NOMBRE_CATEGORIA[x.c].toLowerCase()} ${conSigno(x.d)}`).join(' y ')}.`
      : '.'
    frase = comparacion + motivo
  }

  return (
    <section className="portada" aria-live="polite">
      <h1>
        <span className="portada-mes">Gastaste en {nombreMes(mes.mes)} {mes.mes.slice(0, 4)}</span>
        <span className="portada-cifra">{pesos(cifra)}</span>
      </h1>
      <p className="portada-frase">{frase}</p>
    </section>
  )
}

function Vacio({ onElegir }: { onElegir: () => void }) {
  return (
    <section className="vacio">
      <h1>Arrastrá acá tus boletas y resúmenes</h1>
      <p>
        Leo boletas de SECHEEP y Aguas de Corrientes, y resúmenes de Mercado Pago, ARQ y Brubank, en PDF.
        Todo queda en esta compu.
      </p>
      <button onClick={onElegir}>Elegir archivos</button>
    </section>
  )
}

// -------------------------------------------------------------------- carga

const ESTADO_CARGA: Record<ResultadoCarga['estado'], (r: ResultadoCarga) => string> = {
  cargado: (r) => `Cargado: ${[r.facturas && `${r.facturas} ${r.facturas === 1 ? 'factura' : 'facturas'}`,
    r.pagos && `${r.pagos} ${r.pagos === 1 ? 'pago' : 'pagos'}`].filter(Boolean).join(' y ') || 'sin servicios conocidos'}`,
  ya_cargado: () => 'Ya estaba cargado',
  sin_lector: () => 'No reconozco este documento',
  error: () => 'No se pudo leer',
}

function Carga({ onCargado, children }: { onCargado: () => void; children: (abrir: () => void) => React.ReactNode }) {
  const selector = useRef<HTMLInputElement>(null)
  const [arrastrando, setArrastrando] = useState(false)
  const [subiendo, setSubiendo] = useState(false)
  const [resultados, setResultados] = useState<ResultadoCarga[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const profundidad = useRef(0)

  async function subir(archivos: File[]) {
    if (!archivos.length) return
    setSubiendo(true)
    setError(null)
    try {
      setResultados(await api.subir(archivos))
      onCargado()
    } catch (e) {
      setError(`No se pudieron cargar: ${(e as Error).message}`)
    } finally {
      setSubiendo(false)
    }
  }

  const conArchivos = (e: React.DragEvent) => e.dataTransfer.types.includes('Files')

  return (
    <div
      className="raiz"
      onDragEnter={(e) => { if (conArchivos(e)) { profundidad.current++; setArrastrando(true) } }}
      onDragLeave={() => { if (--profundidad.current <= 0) { profundidad.current = 0; setArrastrando(false) } }}
      onDragOver={(e) => { if (conArchivos(e)) e.preventDefault() }}
      onDrop={(e) => {
        e.preventDefault()
        profundidad.current = 0
        setArrastrando(false)
        subir([...e.dataTransfer.files])
      }}
    >
      {children(() => selector.current?.click())}
      <input ref={selector} type="file" multiple accept={ACEPTA} hidden
        onChange={(e) => { subir([...(e.target.files ?? [])]); e.target.value = '' }} />

      <div className={`soltar${arrastrando ? ' visible' : ''}`} aria-hidden={!arrastrando}>
        <p>Soltá para cargar</p>
      </div>

      {(subiendo || resultados || error) && (
        <aside className="informe" role="status" aria-live="polite">
          {subiendo && <p>Leyendo los documentos…</p>}
          {error && <p className="aviso-error">{error}</p>}
          {resultados && !subiendo && (
            <>
              <ul>
                {resultados.map((r, i) => (
                  <li key={i} className={`informe-${r.estado}`}>
                    <strong>{r.ruta}</strong>
                    <span>{ESTADO_CARGA[r.estado](r)}</span>
                    {r.dudas.map((d, k) => <span key={k} className="duda">{d.motivo}</span>)}
                  </li>
                ))}
              </ul>
              <button className="secundario" onClick={() => setResultados(null)}>Cerrar</button>
            </>
          )}
        </aside>
      )}
    </div>
  )
}

// --------------------------------------------------------------------- tema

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
    <button className="secundario" onClick={() => setTema(tema === 'oscuro' ? 'claro' : 'oscuro')}>
      {tema === 'oscuro' ? 'Tema claro' : 'Tema oscuro'}
    </button>
  )
}
