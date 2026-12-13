// Pestaña Deudas: el plan para salir (en vivo mientras movés el monto), las tarjetas en el orden en que se
// pagan, el presupuesto, "¿y si…?", suscripciones contra deudas y la carta para negociar.
// Todos los números salen de la API; acá sólo se muestran.
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { CampoPesos, Logo, sinMovimiento, useDemorado, useReordenAnimado } from './comun'
import {
  type Deuda, type Metodo, type Plan, type Presupuesto, type QuePasaSi, type RespuestaPlan, type Suscripcion,
  type TipoDeuda, api, mesCortoDeFecha, mesDeFecha, pesos, porcentaje,
} from './datos'
import { colorDeDeuda } from './Inicio'

type Avisar = (mensaje: string) => void

export function Deudas({ deudas, onCambio, avisar }: { deudas: Deuda[]; onCambio: () => void; avisar: Avisar }) {
  const [monto, setMonto] = useState('')
  const [metodo, setMetodo] = useState<Metodo>('avalancha')
  const [respuesta, setRespuesta] = useState<RespuestaPlan | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [presupuesto, setPresupuesto] = useState<Presupuesto | null>(null)
  const [cartaDe, setCartaDe] = useState<Deuda | null>(null)
  const [recien, setRecien] = useState<number | null>(null)
  const montoPedido = useDemorado(monto, 250)
  const cerrarCarta = useCallback(() => setCartaDe(null), [])

  const recargarPresupuesto = () => api.presupuesto().then(setPresupuesto).catch(() => setPresupuesto(null))
  useEffect(() => { recargarPresupuesto() }, [deudas])

  useEffect(() => {
    const control = new AbortController()
    api.plan(montoPedido || undefined, metodo, control.signal)
      .then((r) => {
        setRespuesta(r)
        setError(null)
        // La primera vez sin monto, el plan usa lo disponible del presupuesto: lo mostramos en el campo.
        // Sólo si el campo sigue vacío: no pisa lo que la persona ya empezó a escribir.
        if (!montoPedido) setMonto((actual) => actual || String(Math.round(Number(r.tipo === 'plan' ? r.plan.monto_mensual : r.no_alcanza.monto_mensual))))
      })
      .catch((e: Error) => {
        if (e.name === 'AbortError') return
        setRespuesta(null)
        setError(e.message)
      })
    return () => control.abort()
  }, [montoPedido, metodo, deudas])

  const abiertas = deudas.filter((d) => !d.pagada)
  const pagadas = deudas.filter((d) => d.pagada)
  const plan = respuesta?.tipo === 'plan' ? respuesta.plan : null
  // Sólo se puede seguir el plan que está en pantalla: mismo monto y método que los controles.
  const listo = Boolean(plan && plan.termina && abiertas.length && montoPedido === monto
    && plan.metodo === metodo && Number(plan.monto_mensual) === Number(monto))

  async function marcar(d: Deuda, pagada: boolean) {
    try {
      await api.pagada(d.id, pagada)
      setRecien(pagada ? d.id : null)
      onCambio()
      if (pagada) avisar(`Cerraste ${d.nombre}.`)
    } catch (e) {
      avisar(`No se pudo marcar: ${(e as Error).message}`)
    }
  }

  async function borrar(d: Deuda) {
    if (!window.confirm(`¿Borrar ${d.nombre}? Se saca de la lista y del plan.`)) return
    try {
      await api.borrarDeuda(d.id)
      onCambio()
      avisar(`Borraste ${d.nombre}.`)
    } catch (e) {
      avisar(`No se pudo borrar: ${(e as Error).message}`)
    }
  }

  async function seguir() {
    try {
      const r = await api.seguir(monto, metodo)
      avisar(r.fecha_fin ? `Guardado. Si te atrasás de ${mesDeFecha(r.fecha_fin)}, te aviso en Para revisar.` : 'Plan guardado.')
      onCambio()
    } catch (e) {
      avisar(`No se pudo guardar: ${(e as Error).message}`)
    }
  }

  return (
    <div className="deudas-v">
      <div className="col">
        <section className="caja" aria-labelledby="plan-tit">
          <Encabezado respuesta={respuesta} error={error} hayDeudas={abiertas.length > 0}
            todasCerradas={abiertas.length === 0 && pagadas.length > 0} monto={monto} />
          {abiertas.length > 0 && (
            <>
              <div className="controles">
                <CampoPesos id="monto" etiqueta="Puedo poner por mes" grande valor={monto} onCambio={setMonto} />
                <div className="campo" style={{ flex: '1 1 200px' }}>
                  <label htmlFor="rango-monto">Probá otros montos</label>
                  <input id="rango-monto" className="rango" type="range" min={0} step={1000}
                    max={Math.max(200000, Math.ceil(abiertas.reduce((a, d) => a + Number(d.saldo), 0) / 10000) * 10000)}
                    value={Number(monto) || 0} onChange={(e) => setMonto(e.target.value)} />
                </div>
                <div className="campo">
                  <span className="et" id="met-et">Qué pago primero</span>
                  <div className="seg" role="group" aria-labelledby="met-et">
                    <button aria-pressed={metodo === 'avalancha'} onClick={() => setMetodo('avalancha')}>La que más interés cobra</button>
                    <button aria-pressed={metodo === 'bola_de_nieve'} onClick={() => setMetodo('bola_de_nieve')}>La más chica</button>
                  </div>
                </div>
              </div>
              {plan && <Resultado plan={plan} metodo={metodo} deudas={deudas} />}
              {respuesta?.tipo === 'no_alcanza' && (
                <ul className="consejos">{respuesta.consejos.map((c) => <li key={c}>{c}</li>)}</ul>
              )}
              {respuesta?.sin_colchon && (
                <p className="ayuda" style={{ marginTop: 12 }}>
                  Con el colchón para imprevistos no alcanzaba para los mínimos, así que este plan lo usa. Volvé a armarlo apenas puedas.
                </p>
              )}
              <div className="plan-acciones">
                <button className="boton verde" disabled={!listo} onClick={seguir}>Seguir este plan</button>
                <button className="boton claro" disabled={!plan} onClick={() => window.print()}>Imprimir</button>
                {respuesta?.seguido && (
                  <span className="seguido">
                    Seguís el plan de {pesos(Number(respuesta.seguido.monto))} por mes
                    {respuesta.seguido.fecha_fin ? `, hasta ${mesDeFecha(respuesta.seguido.fecha_fin)}` : ''}.
                  </span>
                )}
              </div>
            </>
          )}
          <p className="aviso">Cálculo con los números de tus resúmenes y lo que cargaste. No es asesoramiento financiero profesional.</p>
        </section>

        {listo && <QuePasaSiCaja monto={montoPedido} metodo={metodo} deudas={deudas} />}
        {listo && <SuscripcionesCaja monto={montoPedido} metodo={metodo} deudas={deudas} />}
        <PresupuestoCaja presupuesto={presupuesto} onCambio={recargarPresupuesto} avisar={avisar}
          usar={(disponible) => setMonto(disponible)} />
      </div>

      <div className="col">
        <Tarjetas abiertas={abiertas} pagadas={pagadas} todas={deudas} respuesta={respuesta} recien={recien}
          onPagada={marcar} onCarta={setCartaDe} onBorrar={borrar} />
        <AgregarDeuda onAgregada={(d) => { onCambio(); avisar(`Agregaste ${d.nombre}.`) }} />
      </div>

      {cartaDe && <Carta deuda={cartaDe} onCerrar={cerrarCarta} avisar={avisar} />}
    </div>
  )
}

// ---------------------------------------------------------------- encabezado

function Encabezado({ respuesta, error, hayDeudas, todasCerradas, monto }: {
  respuesta: RespuestaPlan | null; error: string | null; hayDeudas: boolean; todasCerradas: boolean; monto: string
}) {
  let titulo: string, bajada: string
  if (todasCerradas) {
    titulo = 'Cerraste todas tus deudas'
    bajada = 'Si aparece una nueva, la anotás acá al lado o subís el resumen en Documentos.'
  } else if (!hayDeudas) {
    titulo = 'No tenés deudas cargadas'
    bajada = 'Subí el resumen de tu tarjeta en Documentos o anotá un préstamo acá al lado.'
  } else if (error) {
    titulo = '¿Cuánto podés poner por mes?'
    bajada = error.includes('cuánto') ? 'Escribí el monto, o cargá tu ingreso en el presupuesto de abajo y lo calculo.' : error
  } else if (!respuesta) {
    titulo = 'Armando el plan…'
    bajada = ''
  } else if (respuesta.tipo === 'no_alcanza') {
    titulo = `Te faltan ${pesos(Number(respuesta.no_alcanza.falta))} por mes para cubrir los mínimos`
    bajada = `Los mínimos suman ${pesos(Number(respuesta.no_alcanza.minimos))}. Si no llegás, priorizá en este orden: ${respuesta.no_alcanza.prioridad.join(', ')}.`
  } else if (!respuesta.plan.termina) {
    titulo = `Con ${pesos(Number(monto))} por mes la deuda no baja`
    bajada = respuesta.plan.necesario_para_que_baje
      ? `Los intereses se comen el pago. Hace falta al menos ${pesos(Number(respuesta.plan.necesario_para_que_baje))} por mes para que empiece a bajar.`
      : 'Los intereses se comen el pago.'
  } else {
    titulo = respuesta.plan.fecha_fin ? `Quedás libre en ${mesDeFecha(respuesta.plan.fecha_fin)}` : 'No te quedan deudas'
    bajada = 'Pagás el mínimo de todas. Lo que sobra va entero a una sola hasta cerrarla, y después a la siguiente.'
  }
  return (
    <div className="plan-cab" aria-live="polite">
      <h1 id="plan-tit">{titulo}</h1>
      {bajada && <p>{bajada}</p>}
    </div>
  )
}

// ---------------------------------------------------------------- resultado

function Resultado({ plan, metodo, deudas }: { plan: Plan; metodo: Metodo; deudas: Deuda[] }) {
  if (!plan.termina) return <Curva plan={plan} deudas={deudas} />
  const otro: Metodo = metodo === 'avalancha' ? 'bola_de_nieve' : 'avalancha'
  const dif = Number(plan.comparacion[otro].intereses) - Number(plan.intereses)
  const minimos = plan.comparacion.solo_minimos
  return (
    <>
      <p className="ayuda">
        {metodo === 'avalancha'
          ? 'Empezar por la más cara es lo que menos intereses te cuesta.'
          : 'Empezar por la más chica te deja cerrar una deuda antes; a mucha gente eso la ayuda a no abandonar.'}
      </p>
      <div className="comparo">
        <div><span className="gris">Intereses en total</span><b>{pesos(Number(plan.intereses))}</b></div>
        <div><span className="gris">Meses</span><b>{plan.meses}</b></div>
        <div className={dif < 0 ? 'peor' : dif > 0 ? 'mejor' : ''}>
          <span className="gris">Contra el otro orden</span>
          <b>{dif === 0 ? 'igual' : dif > 0 ? `ahorrás ${pesos(dif)}` : `pagás ${pesos(-dif)} más`}</b>
        </div>
        <div className="peor">
          <span className="gris">Pagando sólo el mínimo</span>
          <b>{minimos.termina && minimos.meses ? `${minimos.meses} meses, ${pesos(Number(minimos.intereses))}` : 'no terminás nunca'}</b>
        </div>
      </div>
      <Curva plan={plan} deudas={deudas} />
    </>
  )
}

function pasoLindo(max: number) {
  const bruto = max / 3
  const base = 10 ** Math.floor(Math.log10(bruto || 1))
  return [1, 2, 2.5, 5, 10].map((k) => k * base).find((p) => p >= bruto) ?? base * 10
}

const miles = (v: number) => (v >= 1e6 ? `$ ${(v / 1e6).toLocaleString('es-AR', { maximumFractionDigits: 1 })} M`
  : v ? `$ ${Math.round(v / 1000)} mil` : '$ 0')

function Curva({ plan, deudas }: { plan: Plan; deudas: Deuda[] }) {
  const caja = useRef<HTMLDivElement>(null)
  const [W, setW] = useState(700)
  const [puntoElegido, setPunto] = useState<number | null>(null)
  useEffect(() => {
    const el = caja.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const serie = plan.serie.map((fila) => fila.map(Number))
  const n = serie.length - 1
  // Si llega un plan más corto con el mouse encima, el globo se queda en el último mes y no se rompe.
  const punto = puntoElegido === null ? null : Math.min(puntoElegido, n)
  if (n < 1 || !plan.deudas.length) return null
  const H = 250, x0 = 58, y0 = 24, w = W - x0 - 10, h = 190
  const total = (fila: number[]) => fila.reduce((a, b) => a + b, 0)
  const max = Math.max(1, ...serie.map(total)) * 1.05
  const X = (i: number) => x0 + (i / n) * w
  const Y = (v: number) => y0 + h - (v / max) * h
  const paso = pasoLindo(max)
  const marcas: number[] = []
  for (let v = 0; v < max; v += paso) marcas.push(v)

  let base = serie.map(() => 0)
  const areas = plan.deudas.map((d, j) => {
    const arriba = serie.map((fila, i) => base[i] + fila[j])
    const ida = arriba.map((v, i) => `${X(i)},${Y(v)}`).join(' L')
    const vuelta = base.map((v, i) => `${X(i)},${Y(v)}`).reverse().join(' L')
    base = arriba
    return <path key={d.id} d={`M${ida} L${vuelta} Z`}
      fill={`var(--d${colorDeDeuda(deudas, d.id).slice(1)})`} stroke="var(--sup)" strokeWidth={1.5} strokeLinejoin="round" />
  })

  const cierres = new Map<number, string[]>()
  for (const d of plan.deudas) if (d.mes) cierres.set(d.mes, [...(cierres.get(d.mes) ?? []), d.nombre])
  const cadaCuanto = Math.ceil(n / Math.max(4, Math.floor(w / 60)))
  const llave = `${plan.metodo}-${plan.monto_mensual}-${n}`

  function mover(e: React.PointerEvent<SVGRectElement>) {
    const r = e.currentTarget.ownerSVGElement!.getBoundingClientRect()
    const xv = ((e.clientX - r.left) / r.width) * W
    setPunto(Math.max(0, Math.min(n, Math.round(((xv - x0) / w) * n))))
  }

  const etiquetaMes = (i: number) => (i ? mesCortoDeFecha(plan.meses_fechas[i - 1]) : 'hoy')
  return (
    <div className="curva" ref={caja}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Cuánto debés mes a mes: de ${pesos(total(serie[0]))} hoy a ${pesos(total(serie[n]))}.`}>
        {marcas.map((v) => (
          <g key={v}>
            <line className="linea-eje" x1={x0} x2={x0 + w} y1={Y(v)} y2={Y(v)} />
            <text className="rot" x={x0 - 8} y={Y(v) + 4} textAnchor="end">{miles(v)}</text>
          </g>
        ))}
        <g className="areas" key={sinMovimiento() ? 'fijo' : llave}>{areas}</g>
        {[...cierres.keys()].map((mes) => (
          <g className="cierre" key={mes}><line x1={X(mes)} x2={X(mes)} y1={y0} y2={y0 + h} /></g>
        ))}
        {serie.map((_, i) => i % cadaCuanto === 0 && (
          <text key={i} className="rot" x={X(i)} y={y0 + h + 18} textAnchor="middle">{etiquetaMes(i)}</text>
        ))}
        {punto !== null && <line className="guia" x1={X(punto)} x2={X(punto)} y1={y0} y2={y0 + h} />}
        <rect x={x0} y={y0} width={w} height={h} fill="transparent" onPointerMove={mover} onPointerLeave={() => setPunto(null)} />
      </svg>
      {punto !== null && (
        <div className="globo" style={X(punto) > W / 2 ? { right: W - X(punto) + 12 } : { left: X(punto) + 12 }}>
          <b>{punto ? `Después de pagar ${mesDeFecha(plan.meses_fechas[punto - 1])}` : 'Hoy'}</b>
          {plan.deudas.map((d, j) => (
            <div key={d.id}>
              <span><i style={{ background: `var(--d${colorDeDeuda(deudas, d.id).slice(1)})` }} />{d.nombre}</span>
              <span className="num">{pesos(serie[punto][j])}</span>
            </div>
          ))}
          <div className="suma"><span>Total</span><span className="num">{pesos(total(serie[punto]))}</span></div>
        </div>
      )}
      <ul className="leyenda">
        {plan.deudas.map((d) => (
          <li key={d.id}>
            <i style={{ background: `var(--d${colorDeDeuda(deudas, d.id).slice(1)})` }} />
            {d.nombre}
            <span>{d.fecha ? `la cerrás en ${mesCortoDeFecha(d.fecha)} ${d.fecha.slice(0, 4)}` : 'no se cierra'}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// ------------------------------------------------------------------ tarjetas

function Tarjetas({ abiertas, pagadas, todas, respuesta, recien, onPagada, onCarta, onBorrar }: {
  abiertas: Deuda[]; pagadas: Deuda[]; todas: Deuda[]; respuesta: RespuestaPlan | null; recien: number | null
  onPagada: (d: Deuda, pagada: boolean) => void; onCarta: (d: Deuda) => void; onBorrar: (d: Deuda) => void
}) {
  const cierres = new Map(respuesta?.tipo === 'plan' ? respuesta.plan.deudas.map((c) => [c.id, c]) : [])
  const prioridad = respuesta?.tipo === 'no_alcanza' ? respuesta.no_alcanza.prioridad : []
  const rango = (d: Deuda) => cierres.get(d.id)?.orden ?? (prioridad.includes(d.nombre) ? prioridad.indexOf(d.nombre) + 1 : 99)
  const ordenadas = [...abiertas].sort((a, b) => rango(a) - rango(b))
  const lista = [...ordenadas, ...pagadas]
  const contenedor = useReordenAnimado(lista.map((d) => d.id).join(','))

  if (!todas.length) return null
  return (
    <section className="tarjetas" aria-label="Tus deudas en el orden en que se pagan" ref={contenedor}>
      {lista.map((d, i) => {
        const pagada = Boolean(d.pagada)
        const cierre = cierres.get(d.id)
        const minimo = Number(d.tipo === 'prestamo' ? d.cuota ?? d.pago_minimo ?? 0 : d.pago_minimo ?? 0)
        const tasa = porcentaje(d.tna)
        return (
          <article key={d.id} data-clave={d.id} className={`tarjeta ${colorDeDeuda(todas, d.id)}${pagada ? ' pagada' : ''}`}>
            <div className="arriba">
              <div>
                <p className="nombre">{d.nombre}</p>
                <p className="tasa">
                  {tasa === null ? 'sin tasa: el plan la toma sin interés'
                    : d.tasa_origen === 'estimada'
                      ? <span className="estimada" title="El resumen no informa la tasa: es una estimación.">tasa estimada {tasa} anual</span>
                      : `tasa ${tasa} anual`}
                </p>
                {d.tasa_en_criollo && !pagada && <p className="criollo">{d.tasa_en_criollo}</p>}
              </div>
              {!pagada && <span className="orden">{i === 0 ? 'Ahora' : `${i + 1}º`}</span>}
            </div>
            <p className="saldo num">{pesos(Number(d.saldo))}</p>
            <div className="abajo">
              <span>
                {pagada ? 'Cerrada'
                  : cierre?.fecha ? `La cerrás en ${mesDeFecha(cierre.fecha)}`
                    : minimo ? `Mínimo ${pesos(minimo)}` : ''}
              </span>
              <div className="botones">
                {pagada
                  ? <button className="fantasma" onClick={() => onPagada(d, false)}>Reabrir</button>
                  : <>
                      <button onClick={() => onPagada(d, true)}>Ya la pagué</button>
                      <button className="fantasma" onClick={() => onCarta(d)}>Pedir plan de pagos</button>
                      {d.origen === 'manual' && <button className="fantasma" onClick={() => onBorrar(d)}>Borrar</button>}
                    </>}
              </div>
            </div>
            {pagada && <span className={`sello${recien === d.id ? ' cae' : ''}`} aria-hidden="true">PAGADA</span>}
          </article>
        )
      })}
    </section>
  )
}

// ------------------------------------------------------------ agregar deuda

const TIPOS: [TipoDeuda, string][] = [['tarjeta', 'Tarjeta'], ['prestamo', 'Préstamo'], ['otra', 'Otra (a un familiar, fiado)']]

function AgregarDeuda({ onAgregada }: { onAgregada: (d: Deuda) => void }) {
  const [abierto, setAbierto] = useState(false)
  const [nombre, setNombre] = useState('')
  const [tipo, setTipo] = useState<TipoDeuda>('prestamo')
  const [saldo, setSaldo] = useState('')
  const [tna, setTna] = useState('')
  const [minimo, setMinimo] = useState('')
  const [dia, setDia] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [guardando, setGuardando] = useState(false)

  async function guardar(e: React.FormEvent) {
    e.preventDefault()
    if (!nombre.trim() || !saldo) return setError('Poné al menos el nombre y cuánto debés.')
    setGuardando(true)
    setError(null)
    try {
      const d = await api.agregarDeuda({
        nombre, tipo, saldo, tna: tna || undefined, dia_vencimiento: dia ? Number(dia) : undefined,
        ...(tipo === 'prestamo' ? { cuota: minimo || undefined } : { pago_minimo: minimo || undefined }),
      })
      setNombre(''); setSaldo(''); setTna(''); setMinimo(''); setDia(''); setAbierto(false)
      onAgregada(d)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setGuardando(false)
    }
  }

  if (!abierto) {
    return <button className="boton claro no-imprimir" onClick={() => setAbierto(true)}>Anotar otra deuda</button>
  }
  return (
    <section className="caja no-imprimir" aria-labelledby="tit-agregar">
      <div className="caja-tit"><h2 id="tit-agregar">Anotar una deuda</h2></div>
      <form className="form" onSubmit={guardar}>
        <div className="campo">
          <label htmlFor="d-nombre">Nombre</label>
          <div className="entrada"><input id="d-nombre" value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="Préstamo del banco" /></div>
        </div>
        <div className="fila">
          <div className="campo">
            <label htmlFor="d-tipo">Qué es</label>
            <div className="entrada">
              <select id="d-tipo" value={tipo} onChange={(e) => setTipo(e.target.value as TipoDeuda)}>
                {TIPOS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
              </select>
            </div>
          </div>
          <CampoPesos id="d-saldo" etiqueta="Cuánto debés hoy" valor={saldo} onCambio={setSaldo} />
        </div>
        <div className="fila">
          <CampoPesos id="d-minimo" etiqueta={tipo === 'prestamo' ? 'Cuota por mes' : 'Mínimo por mes'} valor={minimo} onCambio={setMinimo} />
          <div className="campo">
            <label htmlFor="d-tna">Tasa anual (TNA)</label>
            <div className="entrada">
              <input id="d-tna" inputMode="decimal" value={tna} onChange={(e) => setTna(e.target.value.replace(/[^\d,.]/g, ''))} />
              <span className="gris">%</span>
            </div>
          </div>
        </div>
        <div className="campo">
          <label htmlFor="d-dia">Día de vencimiento</label>
          <div className="entrada">
            <input id="d-dia" inputMode="numeric" value={dia} onChange={(e) => setDia(e.target.value.replace(/\D/g, '').slice(0, 2))} />
          </div>
        </div>
        <p className="ayuda">Si no sabés la tasa, dejala vacía: el plan la toma sin interés y te lo aclara.</p>
        {error && <p className="aviso-error" role="alert">{error}</p>}
        <div className="pie">
          <button type="button" className="boton claro" onClick={() => setAbierto(false)}>Cancelar</button>
          <button className="boton" disabled={guardando}>{guardando ? 'Guardando…' : 'Agregar'}</button>
        </div>
      </form>
    </section>
  )
}

// --------------------------------------------------------------- presupuesto

function PresupuestoCaja({ presupuesto, onCambio, avisar, usar }: {
  presupuesto: Presupuesto | null; onCambio: () => void; avisar: Avisar; usar: (disponible: string) => void
}) {
  const [ingreso, setIngreso] = useState('')
  // El colchón arranca vacío (con el valor actual de sugerencia): si no se toca, no se cambia;
  // vaciado vuelve al 5% del ingreso; con un número queda fijo.
  const [colchon, setColchon] = useState('')
  const [colchonTocado, setColchonTocado] = useState(false)
  const [gasto, setGasto] = useState({ descripcion: '', monto: '', esencial: true })
  const [error, setError] = useState<string | null>(null)
  const ingresoGuardado = presupuesto?.ingreso ? String(Math.round(Number(presupuesto.ingreso))) : ''

  useEffect(() => { setIngreso(ingresoGuardado) }, [ingresoGuardado])

  async function guardarConfig() {
    setError(null)
    try {
      await api.configurar({
        ingreso_mensual: ingreso, // vacío = sin ingreso cargado
        ...(colchonTocado ? (colchon ? { colchon_mensual: colchon } : { colchon_por_defecto: true }) : {}),
      })
      setColchon('')
      setColchonTocado(false)
      onCambio()
      avisar('Presupuesto guardado.')
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function agregarGasto(e: React.FormEvent) {
    e.preventDefault()
    if (!gasto.descripcion.trim() || !gasto.monto) return setError('Poné qué es y cuánto es por mes.')
    setError(null)
    try {
      await api.agregarGasto(gasto)
      setGasto({ descripcion: '', monto: '', esencial: true })
      onCambio()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function quitar(id: number) {
    try { await api.quitarGasto(id); onCambio() } catch (e) { setError((e as Error).message) }
  }

  if (!presupuesto) return null
  const fijos = presupuesto.fijos.filter((f) => !f.excluido)
  const disponible = presupuesto.disponible === null ? null : Number(presupuesto.disponible)
  return (
    <section className="caja no-imprimir" aria-labelledby="tit-presupuesto">
      <div className="caja-tit"><h2 id="tit-presupuesto">Cuánto te queda para las deudas</h2></div>
      <div className="form">
        <div className="fila">
          <CampoPesos id="p-ingreso" etiqueta="Te entra por mes" valor={ingreso} onCambio={setIngreso} />
          <CampoPesos id="p-colchon" etiqueta="Colchón para imprevistos" valor={colchon}
            onCambio={(v) => { setColchon(v); setColchonTocado(true) }}
            sugerencia={Math.round(Number(presupuesto.colchon)).toLocaleString('es-AR')}
            ayuda="Si lo borrás y guardás, aparto el 5% de lo que te entra." />
        </div>
        <div className="pie"><button className="boton chico" onClick={guardarConfig}>Guardar</button></div>
      </div>

      <ul className="lista-gastos" style={{ marginTop: 14 }}>
        {fijos.map((f) => (
          <li key={`f-${f.descripcion}`}><span>{f.descripcion}<small>de tus boletas</small></span><span className="num">{pesos(Number(f.monto))}</span><span /></li>
        ))}
        {presupuesto.agregados.map((g) => (
          <li key={g.id}>
            <span>{g.descripcion}{g.esencial && <small>esencial</small>}</span>
            <span className="num">{pesos(Number(g.monto))}</span>
            <button className="quitar" onClick={() => quitar(g.id)} aria-label={`Quitar ${g.descripcion}`}>Quitar</button>
          </li>
        ))}
      </ul>

      <form className="form" onSubmit={agregarGasto} style={{ marginTop: 12 }}>
        <div className="fila">
          <div className="campo">
            <label htmlFor="g-desc">Otro gasto fijo</label>
            <div className="entrada"><input id="g-desc" value={gasto.descripcion} placeholder="Alquiler, comida, colectivo"
              onChange={(e) => setGasto({ ...gasto, descripcion: e.target.value })} /></div>
          </div>
          <CampoPesos id="g-monto" etiqueta="Por mes" valor={gasto.monto} onCambio={(m) => setGasto({ ...gasto, monto: m })} />
        </div>
        <div className="pie" style={{ justifyContent: 'space-between' }}>
          <label className="marcar">
            <input type="checkbox" checked={gasto.esencial} onChange={(e) => setGasto({ ...gasto, esencial: e.target.checked })} />
            No lo puedo dejar de pagar
          </label>
          <button className="boton chico claro">Agregar gasto</button>
        </div>
      </form>
      {error && <p className="aviso-error" role="alert" style={{ marginTop: 10 }}>{error}</p>}

      <div className="cuentas">
        {presupuesto.ingreso !== null && <div><span>Te entra</span><span className="num">{pesos(Number(presupuesto.ingreso))}</span></div>}
        <div><span>Gastos fijos</span><span className="num">− {pesos(Number(presupuesto.total_fijos) + Number(presupuesto.total_agregados))}</span></div>
        <div><span>Colchón</span><span className="num">− {pesos(Number(presupuesto.colchon))}</span></div>
        <div className="final">
          <span>Para deudas</span>
          <span className="num">{disponible === null ? 'cargá lo que te entra' : pesos(disponible)}</span>
        </div>
      </div>
      {disponible !== null && disponible > 0 && (
        <div className="pie" style={{ marginTop: 12 }}>
          <button className="boton chico verde" onClick={() => usar(String(Math.round(disponible)))}>Usar este monto en el plan</button>
        </div>
      )}
    </section>
  )
}

// ---------------------------------------------------------------- ¿y si…?

function QuePasaSiCaja({ monto, metodo, deudas }: { monto: string; metodo: Metodo; deudas: Deuda[] }) {
  const [unico, setUnico] = useState('')
  const [extra, setExtra] = useState('')
  const [r, setR] = useState<QuePasaSi | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [calculando, setCalculando] = useState(false)
  const pedido = useDemorado(`${unico}|${extra}`, 300)

  useEffect(() => {
    const [u, x] = pedido.split('|')
    if (!u && !x) { setR(null); return }
    const control = new AbortController()
    setCalculando(true)
    api.quePasaSi(monto, metodo, u, x, control.signal)
      .then((res) => { setR(res); setError(null) })
      .catch((e: Error) => { if (e.name !== 'AbortError') setError(e.message) })
      .finally(() => setCalculando(false))
    return () => control.abort()
  }, [pedido, monto, metodo, deudas])

  const ahorro = r ? Number(r.intereses_menos) : 0
  return (
    <section className="caja no-imprimir" aria-labelledby="tit-si">
      <div className="caja-tit"><h2 id="tit-si">¿Y si pongo algo más?</h2></div>
      <div className="form">
        <div className="fila">
          <CampoPesos id="si-unico" etiqueta="Un pago extra hoy" valor={unico} onCambio={setUnico} ayuda="El aguinaldo, una venta, un ahorro." />
          <CampoPesos id="si-extra" etiqueta="Más por mes" valor={extra} onCambio={setExtra} />
        </div>
        {error && <p className="aviso-error" role="alert">{error}</p>}
        {r && (
          <div className={`resultado-si${calculando ? ' calculando' : ''}`} aria-live="polite">
            <b>
              {r.meses_menos && r.meses_menos > 0
                ? `Terminás ${r.meses_menos} ${r.meses_menos === 1 ? 'mes' : 'meses'} antes`
                : 'Terminás el mismo mes'}
            </b>
            <span>
              {ahorro > 0 ? `y pagás ${pesos(ahorro)} menos de intereses.` : 'Los intereses casi no cambian.'}
              {r.despues.fecha_fin && ` Quedarías libre en ${mesDeFecha(r.despues.fecha_fin)}.`}
            </span>
          </div>
        )}
      </div>
    </section>
  )
}

// ------------------------------------------------------- suscripciones vs deudas

function SuscripcionesCaja({ monto, metodo, deudas }: { monto: string; metodo: Metodo; deudas: Deuda[] }) {
  const [lista, setLista] = useState<Suscripcion[] | null>(null)
  useEffect(() => {
    api.suscripciones(monto, metodo).then(setLista).catch(() => setLista(null))
  }, [monto, metodo, deudas])
  if (!lista?.length) return null
  return (
    <section className="caja no-imprimir" aria-labelledby="tit-subs">
      <div className="caja-tit"><h2 id="tit-subs">Tus suscripciones, en meses de deuda</h2></div>
      <p className="ayuda" style={{ marginBottom: 8 }}>Si esa plata fuera a las deudas. Es para decidir con números, no te decimos que la des de baja.</p>
      <ul className="subs">
        {lista.map((s) => (
          <li key={s.servicio_id}>
            <Logo nombre={s.servicio} chico />
            <span>
              {s.servicio}
              <small>
                {s.meses_menos && s.meses_menos > 0 ? `${s.meses_menos} ${s.meses_menos === 1 ? 'mes' : 'meses'} antes` : 'casi lo mismo'}
                {Number(s.intereses_menos) > 0 && `, ${pesos(Number(s.intereses_menos))} menos de intereses`}
              </small>
            </span>
            <span className="num">{pesos(Number(s.por_mes))}/mes</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

// --------------------------------------------------------------------- carta

function Carta({ deuda, onCerrar, avisar }: { deuda: Deuda; onCerrar: () => void; avisar: Avisar }) {
  const [cuota, setCuota] = useState('')
  const [texto, setTexto] = useState('')
  const pedido = useDemorado(cuota, 300)
  const area = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    api.carta(deuda.id, pedido || undefined).then((r) => setTexto(r.carta)).catch((e: Error) => setTexto(e.message))
  }, [deuda.id, pedido])

  useEffect(() => {
    area.current?.focus()
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar() }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [onCerrar])

  async function copiar() {
    try {
      await navigator.clipboard.writeText(texto)
      avisar('Carta copiada. Pegala en un mail o en el chat del banco.')
    } catch {
      area.current?.select()
      avisar('Seleccioné el texto: copialo con Ctrl+C.')
    }
  }

  return createPortal(
    <div className="carta" onClick={onCerrar}>
      <div className="carta-in" role="dialog" aria-modal="true" aria-labelledby="tit-carta" onClick={(e) => e.stopPropagation()}>
        <h2 id="tit-carta">Pedir un plan de pagos a {deuda.nombre}</h2>
        <p className="ayuda">Revisala y cambiá lo que quieras antes de mandarla. No se manda sola a ningún lado.</p>
        <CampoPesos id="carta-cuota" etiqueta="Cuánto podés pagar por mes (opcional)" valor={cuota} onCambio={setCuota} />
        <textarea ref={area} value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Texto de la carta" />
        <div className="form"><div className="pie">
          <button className="boton claro" onClick={onCerrar}>Cerrar</button>
          <button className="boton" onClick={copiar}>Copiar</button>
        </div></div>
      </div>
    </div>,
    document.body,
  )
}
