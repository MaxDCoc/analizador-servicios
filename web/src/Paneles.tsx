import { useState } from 'react'
import {
  type Aumento, type Hallazgo, type Historial, NOMBRE_CATEGORIA, type Servicio, api, conSigno, fechaCorta, pesos,
} from './datos'

// ---------------------------------------------------------------- hallazgos

const GRAVEDAD = {
  probable_error: { titulo: 'Probable error', icono: '!' },
  para_revisar: { titulo: 'Para revisar', icono: '?' },
}

export function Hallazgos({ hallazgos, onCambio }: { hallazgos: Hallazgo[]; onCambio: () => void }) {
  const [saliendo, setSaliendo] = useState<Set<number>>(new Set())
  const [error, setError] = useState<string | null>(null)
  const orden = [...hallazgos].sort((a, b) =>
    Number(a.estado === 'revisado') - Number(b.estado === 'revisado')
    || Number(b.gravedad === 'probable_error') - Number(a.gravedad === 'probable_error'))

  async function marcar(h: Hallazgo, estado: Hallazgo['estado']) {
    setError(null)
    try {
      await api.marcar(h.id, estado)
      if (estado === 'descartado') {
        setSaliendo((s) => new Set(s).add(h.id))
        setTimeout(onCambio, 320) // deja ver cómo se cierra antes de recargar
      } else onCambio()
    } catch (e) {
      setError(`No se pudo marcar el hallazgo: ${(e as Error).message}`)
    }
  }

  const pendientes = hallazgos.filter((h) => h.estado === 'nuevo').length
  return (
    <section className="panel hallazgos" aria-labelledby="titulo-hallazgos">
      <h2 id="titulo-hallazgos">Qué puede estar mal</h2>
      <p className="bajada">
        {hallazgos.length === 0
          ? 'No encontré nada raro en lo que cargaste.'
          : pendientes === 0
            ? 'Ya revisaste todo lo que encontré.'
            : `${pendientes} ${pendientes === 1 ? 'cosa' : 'cosas'} para mirar.`}
      </p>
      {error && <p className="aviso-error" role="alert">{error}</p>}
      <ul>
        {orden.map((h) => (
          <li key={h.id} className={`hallazgo ${h.gravedad} ${h.estado}${saliendo.has(h.id) ? ' saliendo' : ''}`}>
            <div className="hallazgo-cuerpo">
              <span className="icono" aria-hidden="true">{GRAVEDAD[h.gravedad].icono}</span>
              <div>
                <p className="hallazgo-tipo">
                  {GRAVEDAD[h.gravedad].titulo}
                  {h.estado === 'revisado' && <span className="sello">Revisado</span>}
                </p>
                <p>{h.descripcion}</p>
                <div className="acciones">
                  {h.estado === 'nuevo' && <button onClick={() => marcar(h, 'revisado')}>Ya lo revisé</button>}
                  <button className="secundario" onClick={() => marcar(h, 'descartado')}>Descartar</button>
                </div>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

// ---------------------------------------------------------------- servicios

function montosDe(h: Historial | undefined): number[] {
  if (!h) return []
  if (h.facturas.length) return h.facturas.map((f) => Number(f.total))
  return h.pagos.filter((p) => p.moneda === 'ARS').map((p) => Number(p.monto))
}

function Linea({ valores, color }: { valores: number[]; color: string }) {
  const w = 96, h = 28, pad = 5
  if (valores.length < 2) return <svg width={w} height={h} aria-hidden="true" />
  const min = Math.min(...valores), max = Math.max(...valores)
  const px = (i: number) => pad + (i / (valores.length - 1)) * (w - pad * 2)
  const py = (v: number) => (max === min ? h / 2 : h - pad - ((v - min) / (max - min)) * (h - pad * 2))
  const d = valores.map((v, i) => `${i ? 'L' : 'M'}${px(i)},${py(v)}`).join('')
  const ultimo = valores.length - 1
  return (
    <svg width={w} height={h} aria-hidden="true" className="linea">
      <path d={d} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={px(ultimo)} cy={py(valores[ultimo])} r={4} fill={color} stroke="var(--superficie)" strokeWidth={2} />
    </svg>
  )
}

const COMPONENTES: Record<string, string> = {
  efecto_consumo: 'Consumiste distinto',
  efecto_precio: 'Cambió el precio',
  cargos_fijos: 'Cargos fijos',
  impuestos: 'Impuestos',
  conceptos_nuevos: 'Cargos nuevos',
  conceptos_quitados: 'Lo que ya no figura', // cargos o bonificaciones de la factura anterior
  otros: 'Otros',
}

function Explicacion({ aumento }: { aumento: Aumento | 'cargando' | Error }) {
  if (aumento === 'cargando') return <p className="bajada">Comparando con el anterior…</p>
  if (aumento instanceof Error) return <p className="aviso-error">{aumento.message}</p>
  if (aumento.tipo === 'sin_comparacion') return <p className="bajada">{aumento.motivo}</p>
  if (aumento.tipo === 'pago') {
    const tc = Number(aumento.efecto_tipo_cambio)
    return (
      <p>
        Antes pagabas <strong>{pesos(Number(aumento.anterior))}</strong>, ahora{' '}
        <strong>{pesos(Number(aumento.actual))}</strong> ({conSigno(Number(aumento.diferencia))}).
        {tc !== 0 && <> De eso, {conSigno(tc)} es por el tipo de cambio y {conSigno(Number(aumento.efecto_precio))} por el precio.</>}
      </p>
    )
  }
  const partes = Object.entries(aumento.componentes).map(([k, v]) => [k, Number(v)] as const).filter(([, v]) => v !== 0)
  const maximo = Math.max(1, ...partes.map(([, v]) => Math.abs(v)))
  return (
    <div>
      <p>
        De <strong>{pesos(Number(aumento.anterior_total))}</strong> a{' '}
        <strong>{pesos(Number(aumento.actual_total))}</strong> ({conSigno(Number(aumento.diferencia))}).
        Así se reparte la diferencia:
      </p>
      <ul className="componentes">
        {partes.map(([k, v]) => (
          <li key={k}>
            <span>{COMPONENTES[k] ?? k}</span>
            <span className="componente-barra" aria-hidden="true">
              <span className={v > 0 ? 'sube' : 'baja'} style={{ width: `${(Math.abs(v) / maximo) * 50}%` }} />
            </span>
            <span className="cifra">{conSigno(v)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function Servicios({ servicios, historiales }: { servicios: Servicio[]; historiales: Record<number, Historial> }) {
  const [abierto, setAbierto] = useState<number | null>(null)
  const [aumentos, setAumentos] = useState<Record<number, Aumento | 'cargando' | Error>>({})

  async function alternar(s: Servicio) {
    if (abierto === s.id) return setAbierto(null)
    setAbierto(s.id)
    setAumentos((a) => ({ ...a, [s.id]: 'cargando' }))
    try {
      const r = await api.aumento(s.id)
      setAumentos((a) => ({ ...a, [s.id]: r }))
    } catch (e) {
      setAumentos((a) => ({ ...a, [s.id]: e as Error }))
    }
  }

  const ordenados = [...servicios].sort((a, b) => Number(b.ultimo_monto ?? 0) - Number(a.ultimo_monto ?? 0))
  return (
    <section className="panel servicios" aria-labelledby="titulo-servicios">
      <h2 id="titulo-servicios">Tus servicios</h2>
      <p className="bajada">Tocá uno para ver por qué cambió el último monto.</p>
      <ul>
        {ordenados.map((s) => {
          const color = `var(--serie-${s.categoria})`
          const abiertoAca = abierto === s.id
          return (
            <li key={s.id} className={`servicio${abiertoAca ? ' abierto' : ''}`}>
              <button className="servicio-fila" aria-expanded={abiertoAca} onClick={() => alternar(s)}>
                <span className="punto grande" style={{ background: color }} aria-hidden="true" />
                <span className="servicio-nombre">
                  <strong>{s.proveedor}</strong>
                  <span>
                    {NOMBRE_CATEGORIA[s.categoria]}
                    {s.ultima_fecha && `, el último del ${fechaCorta(s.ultima_fecha)}`}
                  </span>
                </span>
                <Linea valores={montosDe(historiales[s.id])} color={color} />
                <span className="cifra">{s.ultimo_monto ? pesos(Number(s.ultimo_monto)) : '—'}</span>
              </button>
              <div className="desplegable">
                <div>{abiertoAca && aumentos[s.id] && <Explicacion aumento={aumentos[s.id]} />}</div>
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
