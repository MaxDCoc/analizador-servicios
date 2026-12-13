// Pestaña Inicio: el mes, lo que hay para revisar, los servicios, lo que vence y cómo vas con las deudas.
import { useState } from 'react'
import { Linea, Logo, useCifraAnimada } from './comun'
import {
  type Aumento, CATEGORIAS, type Deuda, type Hallazgo, type Historial, type Mes, NOMBRE_CATEGORIA, type Progreso,
  type Servicio, type Vencimiento, api, conSigno, diaDeFecha, fechaCorta, mesCortoDeFecha, nombreMes, pesos,
} from './datos'

export interface DatosInicio {
  servicios: Servicio[]
  meses: Mes[]
  hallazgos: Hallazgo[]
  historiales: Record<number, Historial>
  deudas: Deuda[]
  progreso: Progreso
  vencimientos: Vencimiento[]
}

export function Inicio({ datos, onCambio, irADeudas }: {
  datos: DatosInicio; onCambio: () => void; irADeudas: () => void
}) {
  return (
    <div className="inicio">
      <div className="col">
        {datos.meses.length > 0 && <ElMes meses={datos.meses} />}
        <Bandeja hallazgos={datos.hallazgos} onCambio={onCambio} />
        {datos.servicios.length > 0 && <Servicios servicios={datos.servicios} historiales={datos.historiales} />}
      </div>
      <div className="col">
        <SeViene vencimientos={datos.vencimientos} />
        <ResumenDeudas deudas={datos.deudas} progreso={datos.progreso} irADeudas={irADeudas} />
      </div>
    </div>
  )
}

// ------------------------------------------------------------------- el mes

function ElMes({ meses }: { meses: Mes[] }) {
  const [i, setI] = useState(meses.length - 1)
  const indice = Math.min(i, meses.length - 1)
  const mes = meses[indice]
  const total = Number(mes.total)
  const cifra = useCifraAnimada(total)
  const anterior = indice > 0 ? meses[indice - 1] : null
  const previo = anterior ? Number(anterior.total) : 0
  const pct = anterior && previo ? Math.round(((total - previo) / previo) * 100) : null
  const ultimos = meses.slice(-12)
  const max = Math.max(1, ...ultimos.map((m) => Number(m.total)))
  const partes = CATEGORIAS.filter((c) => Number(mes.por_categoria[c] ?? 0) > 0)
    .sort((a, b) => Number(mes.por_categoria[b]) - Number(mes.por_categoria[a]))

  return (
    <section className="mes" aria-label="Gasto del mes">
      <div>
        <div className="mes-nav">
          <button aria-label="Mes anterior" disabled={indice === 0} onClick={() => setI(indice - 1)}>‹</button>
          <span aria-live="polite">{nombreMes(mes.mes)} {mes.mes.slice(0, 4)}</span>
          <button aria-label="Mes siguiente" disabled={indice === meses.length - 1} onClick={() => setI(indice + 1)}>›</button>
        </div>
        <p className="total num"><small>$</small>{Math.round(cifra).toLocaleString('es-AR')}</p>
        <p className="delta">
          {anterior && pct !== null
            ? <>
                <span className={`chip ${pct > 0 ? 'sube' : 'baja'}`}>{pct > 0 ? '+' : pct < 0 ? '−' : ''}{Math.abs(pct)}%</span>
                <span className="gris">contra {nombreMes(anterior.mes)}, {pesos(previo)}</span>
              </>
            : <span className="gris">Primer mes con datos: con el próximo ya hay contra qué comparar.</span>}
        </p>
      </div>
      <div className="historia" role="group" aria-label="Elegí el mes">
        {ultimos.map((m) => {
          const k = meses.indexOf(m)
          return (
            <button key={m.mes} aria-pressed={k === indice} aria-label={`${nombreMes(m.mes)}: ${pesos(Number(m.total))}`}
              onClick={() => setI(k)}>
              <i style={{ height: Math.max(4, (Number(m.total) / max) * 54) }} />
              <span>{nombreMes(m.mes).slice(0, 3)}</span>
            </button>
          )
        })}
      </div>
      <div className="reparto">
        <div className="tira" aria-hidden="true">
          {CATEGORIAS.map((c) => (
            <i key={c} style={{ flexGrow: Number(mes.por_categoria[c] ?? 0), background: `var(--serie-${c})`,
              display: Number(mes.por_categoria[c] ?? 0) > 0 ? undefined : 'none' }} />
          ))}
        </div>
        <ul className="categorias">
          {partes.map((c) => (
            <li key={c}>
              <i style={{ background: `var(--serie-${c})` }} />
              <span>{NOMBRE_CATEGORIA[c]}</span>
              <span className="num">{pesos(Number(mes.por_categoria[c]))}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}

// -------------------------------------------------------------- para revisar

const TITULO: Record<string, string> = {
  aumento_sin_consumo: 'Subió sin que consumas más',
  aumento_suscripcion: 'Aumentó la suscripción',
  concepto_nuevo: 'Cargo nuevo',
  deuda_cerrable: 'La podés cerrar',
  lectura_estimada: 'Lectura estimada',
  nivel_subsidio: 'Revisá el subsidio',
  periodo_irregular: 'Período raro',
  plan_corrido: 'El plan se atrasó',
  recargo_mora: 'Recargo por mora',
  suscripcion_nueva: 'Suscripción nueva',
  pago_duplicado: 'Pago duplicado',
}

function Bandeja({ hallazgos, onCambio }: { hallazgos: Hallazgo[]; onCambio: () => void }) {
  const [saliendo, setSaliendo] = useState<Set<number>>(new Set())
  const [error, setError] = useState<string | null>(null)
  const visibles = hallazgos.filter((h) => h.estado !== 'descartado')
    .sort((a, b) => Number(a.estado === 'revisado') - Number(b.estado === 'revisado')
      || Number(b.gravedad === 'probable_error') - Number(a.gravedad === 'probable_error'))
  const nuevos = visibles.filter((h) => h.estado === 'nuevo').length

  async function marcar(h: Hallazgo, estado: Hallazgo['estado']) {
    setError(null)
    try {
      await api.marcar(h.id, estado)
      setSaliendo((s) => new Set(s).add(h.id))
      setTimeout(onCambio, 250) // deja ver cómo se va antes de recargar
    } catch (e) {
      setError(`No se pudo marcar: ${(e as Error).message}`)
    }
  }

  return (
    <section className="caja" aria-labelledby="tit-revisar">
      <div className="caja-tit">
        <h2 id="tit-revisar">Para revisar</h2>
        {nuevos > 0 && <span className="gris num">{nuevos} {nuevos === 1 ? 'cosa' : 'cosas'}</span>}
      </div>
      {error && <p className="aviso-error" role="alert">{error}</p>}
      <ul className="bandeja">
        {visibles.length === 0 && <li className="vacio-chico">Nada para revisar. Cuando aparezca algo raro, lo vas a ver acá.</li>}
        {visibles.map((h) => {
          const esError = h.gravedad === 'probable_error'
          const revisado = h.estado === 'revisado'
          return (
            <li key={h.id} className={`${saliendo.has(h.id) && !revisado ? 'fuera' : ''} ${revisado ? 'revisado' : ''}`}>
              <span className="logo" aria-hidden="true"
                style={{ background: esError ? 'var(--error)' : 'var(--resaltador)', color: esError ? '#fff' : '#15181a' }}>
                {esError ? '!' : '?'}
              </span>
              <p className="tit">
                {TITULO[h.tipo] ?? 'Para mirar'}
                <span className={revisado ? 'marca-ok' : esError ? 'marca-error' : 'marca-revisar'}>
                  {revisado ? 'Revisado' : esError ? 'Probable error' : 'Para revisar'}
                </span>
              </p>
              <p className="cuerpo">{h.descripcion}</p>
              <div className="acciones">
                {!revisado && <button className="boton chico" onClick={() => marcar(h, 'revisado')}>Ya lo revisé</button>}
                <button className="boton chico claro" onClick={() => marcar(h, 'descartado')}>
                  {esError ? 'No es un error' : 'Descartar'}
                </button>
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

// ----------------------------------------------------------------- servicios

function montosDe(h: Historial | undefined): number[] {
  if (!h) return []
  if (h.facturas.length) return h.facturas.map((f) => Number(f.total))
  return h.pagos.filter((p) => p.moneda === 'ARS').map((p) => Number(p.monto))
}

const COMPONENTES: Record<string, string> = {
  efecto_consumo: 'Consumiste distinto',
  efecto_precio: 'Cambió el precio',
  cargos_fijos: 'Cargos fijos',
  impuestos: 'Impuestos',
  conceptos_nuevos: 'Cargos nuevos',
  conceptos_quitados: 'Lo que ya no figura',
  otros: 'Otros',
}

function Explicacion({ aumento }: { aumento: Aumento | 'cargando' | Error }) {
  if (aumento === 'cargando') return <p className="gris">Comparando con el anterior…</p>
  if (aumento instanceof Error) return <p className="aviso-error">{aumento.message}</p>
  if (aumento.tipo === 'sin_comparacion') return <p className="gris">{aumento.motivo}</p>
  if (aumento.tipo === 'pago') {
    const tc = Number(aumento.efecto_tipo_cambio)
    return (
      <p>
        Antes pagabas <strong>{pesos(Number(aumento.anterior))}</strong>, ahora <strong>{pesos(Number(aumento.actual))}</strong>{' '}
        ({conSigno(Number(aumento.diferencia))}).
        {tc !== 0 && <> De eso, {conSigno(tc)} es por el tipo de cambio y {conSigno(Number(aumento.efecto_precio))} por el precio.</>}
      </p>
    )
  }
  const partes = Object.entries(aumento.componentes).map(([k, v]) => [k, Number(v)] as const).filter(([, v]) => v !== 0)
  const maximo = Math.max(1, ...partes.map(([, v]) => Math.abs(v)))
  return (
    <>
      <p>
        De <strong>{pesos(Number(aumento.anterior_total))}</strong> a <strong>{pesos(Number(aumento.actual_total))}</strong>{' '}
        ({conSigno(Number(aumento.diferencia))}). Así se reparte la diferencia:
      </p>
      <ul className="componentes">
        {partes.map(([k, v]) => (
          <li key={k}>
            <span>{COMPONENTES[k] ?? k}</span>
            <span className="componente-barra" aria-hidden="true">
              <span className={v > 0 ? 'sube' : 'baja'} style={{ width: `${(Math.abs(v) / maximo) * 100}%` }} />
            </span>
            <span className="num">{conSigno(v)}</span>
          </li>
        ))}
      </ul>
    </>
  )
}

function Servicios({ servicios, historiales }: { servicios: Servicio[]; historiales: Record<number, Historial> }) {
  const [abierto, setAbierto] = useState<number | null>(null)
  const [aumentos, setAumentos] = useState<Record<number, Aumento | 'cargando' | Error>>({})

  async function alternar(s: Servicio) {
    if (abierto === s.id) return setAbierto(null)
    setAbierto(s.id)
    const ya = aumentos[s.id]
    if (ya && ya !== 'cargando' && !(ya instanceof Error)) return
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
    <section className="caja" aria-labelledby="tit-servicios">
      <div className="caja-tit"><h2 id="tit-servicios">Servicios</h2><span className="gris">tocá uno para ver por qué cambió</span></div>
      <table className="tabla">
        <thead>
          <tr><th>Servicio</th><th className="ocultable">Último</th><th className="ocultable">Tendencia</th>
            <th className="der">Monto</th><th className="der">Contra el anterior</th></tr>
        </thead>
        <tbody>
          {ordenados.flatMap((s) => {
            const montos = montosDe(historiales[s.id])
            const dif = montos.length > 1 ? montos[montos.length - 1] - montos[montos.length - 2] : null
            const color = `var(--serie-${s.categoria})`
            const aca = abierto === s.id
            return [
              <tr key={s.id} className="fila" onClick={() => alternar(s)}>
                <td>
                  <div className="quien">
                    <button aria-expanded={aca} onClick={(e) => { e.stopPropagation(); alternar(s) }}>
                      <Logo nombre={s.proveedor} color={color} chico />
                      <span>{s.proveedor}<small>{NOMBRE_CATEGORIA[s.categoria]}</small></span>
                    </button>
                  </div>
                </td>
                <td className="num gris ocultable">{s.ultima_fecha ? fechaCorta(s.ultima_fecha) : ''}</td>
                <td className="ocultable"><Linea valores={montos} color={color} /></td>
                <td className="der num"><b>{s.ultimo_monto ? pesos(Number(s.ultimo_monto)) : ''}</b></td>
                <td className="der">
                  {dif === null ? <span className="gris">nuevo</span>
                    : dif === 0 ? <span className="gris">igual</span>
                      : <span className={`chip num ${dif > 0 ? 'sube' : 'baja'}`}>{conSigno(dif)}</span>}
                </td>
              </tr>,
              <tr key={`${s.id}-d`} className="detalle">
                <td colSpan={5}>
                  <div className={`desplegable${aca ? ' abierto' : ''}`}>
                    <div><div className="explica">{aca && aumentos[s.id] && <Explicacion aumento={aumentos[s.id]} />}</div></div>
                  </div>
                </td>
              </tr>,
            ]
          })}
        </tbody>
      </table>
    </section>
  )
}

// ------------------------------------------------------------------ se viene

function SeViene({ vencimientos }: { vencimientos: Vencimiento[] }) {
  const ahora = Date.now()
  const pronto = (iso: string) => (new Date(iso + 'T00:00:00').getTime() - ahora) / 86400000 < 4
  return (
    <section className="caja" aria-labelledby="tit-vence">
      <div className="caja-tit"><h2 id="tit-vence">Se viene</h2><span className="gris">próximos 15 días</span></div>
      <ul className="vence">
        {vencimientos.length === 0 && <li className="vacio-chico">No hay vencimientos a la vista.</li>}
        {vencimientos.map((v) => (
          <li key={`${v.tipo}-${v.que}-${v.fecha}`} className={pronto(v.fecha) ? 'pronto' : ''}>
            <div className="dia"><b>{String(diaDeFecha(v.fecha)).padStart(2, '0')}</b><span>{mesCortoDeFecha(v.fecha)}</span></div>
            <p className="que">{v.que}<small>{v.detalle}</small></p>
            <p className="num">{v.estimado ? '≈ ' : ''}{pesos(Number(v.monto))}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}

// -------------------------------------------------------------------- deudas

// Cada deuda tiene siempre el mismo color, en la tarjeta, la pila y la curva.
export const colorDeDeuda = (deudas: { id: number }[], id: number) =>
  `c${Math.max(0, [...deudas].sort((a, b) => a.id - b.id).findIndex((d) => d.id === id)) % 6}`

function ResumenDeudas({ deudas, progreso, irADeudas }: { deudas: Deuda[]; progreso: Progreso; irADeudas: () => void }) {
  const abiertas = deudas.filter((d) => !d.pagada)
  const debes = useCifraAnimada(Number(progreso.debes))
  const avance = progreso.total ? progreso.cerradas / progreso.total : 0
  return (
    <section className="caja" aria-labelledby="tit-deudas">
      <div className="caja-tit">
        <h2 id="tit-deudas">Deudas</h2>
        <button className="vinculo" onClick={irADeudas}>{deudas.length ? 'Ver el plan' : 'Cargar una deuda'}</button>
      </div>
      {deudas.length === 0
        ? <p className="gris">Cuando cargues un resumen de tarjeta o anotes un préstamo, acá vas a ver cuánto debés y cuándo terminás.</p>
        : <>
            <p className="libre num">{abiertas.length ? `Debés ${pesos(debes)}` : 'No debés nada'}</p>
            <p className="libre-sub">
              {abiertas.length ? 'En la pestaña Deudas armás el plan para salir.' : 'Cerraste todas tus deudas.'}
            </p>
            {abiertas.length > 0 && (
              <div className="pila">
                {abiertas.map((d) => (
                  <div key={d.id} className={`mini ${colorDeDeuda(deudas, d.id)}`}>
                    <span>{d.nombre}</span><span className="num">{pesos(Number(d.saldo))}</span>
                  </div>
                ))}
              </div>
            )}
            <div className="avance">
              <span>Cerraste {progreso.cerradas} de {progreso.total}</span>
              <div className="barra-avance" aria-hidden="true"><i style={{ transform: `scaleX(${avance})` }} /></div>
            </div>
          </>}
    </section>
  )
}
