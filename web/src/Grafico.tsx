import { useEffect, useMemo, useRef, useState } from 'react'
import { CATEGORIAS, type Categoria, type Mes, NOMBRE_CATEGORIA, mesCorto, nombreMes, pesos, pesosCorto } from './datos'

const ALTO = 240
const MARGEN = { arriba: 12, abajo: 28, izq: 52, der: 8 }
const SEPARACION = 2 // hueco del color del fondo entre segmentos

// Rectángulo con sólo las esquinas de arriba redondeadas: la barra queda apoyada en la base.
function techoRedondeado(x: number, y: number, w: number, h: number, r: number) {
  const rr = Math.min(r, w / 2, h)
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`
}

function marcasDelEje(max: number) {
  const paso = 10 ** Math.floor(Math.log10(max / 3))
  const salto = [1, 2, 2.5, 5, 10].map((m) => m * paso).find((s) => max / s <= 4) ?? paso * 10
  const marcas = []
  for (let v = 0; v <= max + salto * 0.999; v += salto) marcas.push(v)
  return marcas
}

interface Props {
  meses: Mes[]
  elegido: string
  onElegir: (mes: string) => void
}

export function Grafico({ meses, elegido, onElegir }: Props) {
  const caja = useRef<HTMLDivElement>(null)
  const [ancho, setAncho] = useState(720)
  const [encima, setEncima] = useState<number | null>(null)
  const [comoTabla, setComoTabla] = useState(false)

  useEffect(() => {
    if (!caja.current) return
    const o = new ResizeObserver(([e]) => setAncho(Math.max(280, e.contentRect.width)))
    o.observe(caja.current)
    return () => o.disconnect()
  }, [comoTabla])

  const presentes = useMemo(
    () => CATEGORIAS.filter((c) => meses.some((m) => Number(m.por_categoria[c] ?? 0) > 0)),
    [meses],
  )
  const marcas = marcasDelEje(Math.max(1, ...meses.map((m) => Number(m.total))))
  const tope = marcas[marcas.length - 1]
  const plotAncho = ancho - MARGEN.izq - MARGEN.der
  const plotAlto = ALTO - MARGEN.arriba - MARGEN.abajo
  const banda = plotAncho / Math.max(1, meses.length)
  const barra = Math.min(64, banda * 0.58)
  const y = (v: number) => MARGEN.arriba + plotAlto - (v / tope) * plotAlto

  return (
    <section className="grafico" aria-labelledby="titulo-grafico">
      <div className="grafico-cabecera">
        <h2 id="titulo-grafico">Gasto por mes</h2>
        <ul className="leyenda">
          {presentes.map((c) => (
            <li key={c}><span className="punto" style={{ background: `var(--serie-${c})` }} />{NOMBRE_CATEGORIA[c]}</li>
          ))}
        </ul>
        <button className="enlace" onClick={() => setComoTabla(!comoTabla)} aria-pressed={comoTabla}>
          {comoTabla ? 'Ver gráfico' : 'Ver como tabla'}
        </button>
      </div>

      {comoTabla ? (
        <div className="tabla-scroll">
          <table className="tabla">
            <thead>
              <tr><th scope="col">Mes</th>{presentes.map((c) => <th scope="col" key={c}>{NOMBRE_CATEGORIA[c]}</th>)}<th scope="col">Total</th></tr>
            </thead>
            <tbody>
              {meses.map((m) => (
                <tr key={m.mes}>
                  <th scope="row">{nombreMes(m.mes)} {m.mes.slice(0, 4)}</th>
                  {presentes.map((c) => <td key={c}>{m.por_categoria[c] ? pesos(Number(m.por_categoria[c])) : '—'}</td>)}
                  <td>{pesos(Number(m.total))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="lienzo" ref={caja} onMouseLeave={() => setEncima(null)}>
          <svg width={ancho} height={ALTO} role="group" aria-label="Gasto mensual por categoría; elegí un mes para ver el detalle">
            {marcas.map((v) => (
              <g key={v} className="eje">
                <line x1={MARGEN.izq} x2={ancho - MARGEN.der} y1={y(v)} y2={y(v)} className={v === 0 ? 'base' : ''} />
                <text x={MARGEN.izq - 8} y={y(v)} dy="0.32em" textAnchor="end">{pesosCorto(v)}</text>
              </g>
            ))}
            {meses.map((m, i) => {
              const x = MARGEN.izq + banda * i + (banda - barra) / 2
              const segmentos: { c: Categoria; y0: number; y1: number }[] = []
              let acumulado = 0
              for (const c of presentes) {
                const v = Number(m.por_categoria[c] ?? 0)
                if (v <= 0) continue
                segmentos.push({ c, y0: y(acumulado), y1: y(acumulado + v) })
                acumulado += v
              }
              const activo = m.mes === elegido
              return (
                <g
                  key={m.mes}
                  className={`mes${activo ? ' activo' : ''}${encima === i ? ' encima' : ''}`}
                  tabIndex={0}
                  role="button"
                  aria-pressed={activo}
                  aria-label={`${nombreMes(m.mes)} ${m.mes.slice(0, 4)}: ${pesos(Number(m.total))}`}
                  onClick={() => onElegir(m.mes)}
                  onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onElegir(m.mes) } }}
                  onMouseEnter={() => setEncima(i)}
                  onFocus={() => setEncima(i)}
                  onBlur={() => setEncima(null)}
                >
                  <rect className="blanco" x={MARGEN.izq + banda * i} y={MARGEN.arriba} width={banda} height={plotAlto} />
                  {segmentos.map((s, k) => {
                    const alto = Math.max(0, s.y0 - s.y1 - (k > 0 ? SEPARACION : 0))
                    return k === segmentos.length - 1 ? (
                      <path key={s.c} d={techoRedondeado(x, s.y1, barra, alto, 4)} fill={`var(--serie-${s.c})`} />
                    ) : (
                      <rect key={s.c} x={x} y={s.y1} width={barra} height={alto} fill={`var(--serie-${s.c})`} />
                    )
                  })}
                  <text className="etiqueta-mes" x={x + barra / 2} y={ALTO - 8} textAnchor="middle">
                    {mesCorto(m.mes)}
                  </text>
                </g>
              )
            })}
          </svg>
          {encima !== null && meses[encima] && (
            <Globo mes={meses[encima]} presentes={presentes} x={MARGEN.izq + banda * encima + banda / 2} ancho={ancho} />
          )}
        </div>
      )}
    </section>
  )
}

function Globo({ mes, presentes, x, ancho }: { mes: Mes; presentes: Categoria[]; x: number; ancho: number }) {
  const aLaIzquierda = x > ancho - 220
  return (
    <div className="globo" style={aLaIzquierda ? { right: ancho - x + 16 } : { left: x + 16 }} aria-hidden="true">
      <p className="globo-titulo">{nombreMes(mes.mes)} {mes.mes.slice(0, 4)}</p>
      <dl>
        {[...presentes].reverse().filter((c) => mes.por_categoria[c]).map((c) => (
          <div key={c}>
            <dt><span className="punto" style={{ background: `var(--serie-${c})` }} />{NOMBRE_CATEGORIA[c]}</dt>
            <dd>{pesos(Number(mes.por_categoria[c]))}</dd>
          </div>
        ))}
        <div className="globo-total"><dt>Total</dt><dd>{pesos(Number(mes.total))}</dd></div>
      </dl>
    </div>
  )
}
