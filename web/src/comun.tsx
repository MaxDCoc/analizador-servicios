// Piezas que usan varias vistas: cifras que cuentan, logos con iniciales, línea chica, campos de pesos.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'

export const sinMovimiento = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Cuenta hasta el número nuevo; con movimiento reducido salta directo.
export function useCifraAnimada(destino: number, duracion = 650) {
  const [valor, setValor] = useState(destino)
  const desde = useRef(destino)
  useEffect(() => {
    if (sinMovimiento()) {
      desde.current = destino
      setValor(destino)
      return
    }
    const inicio = performance.now(), origen = desde.current
    let cuadro = 0
    const paso = (t: number) => {
      const k = Math.min(1, (t - inicio) / duracion)
      const v = origen + (destino - origen) * (1 - (1 - k) ** 3)
      desde.current = v
      setValor(v)
      if (k < 1) cuadro = requestAnimationFrame(paso)
    }
    cuadro = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(cuadro)
  }, [destino, duracion])
  return valor
}

// El valor, recién cuando dejó de cambiar un rato (para no pedirle a la API en cada tecla).
export function useDemorado<T>(valor: T, ms = 300) {
  const [demorado, setDemorado] = useState(valor)
  useEffect(() => {
    const t = setTimeout(() => setDemorado(valor), ms)
    return () => clearTimeout(t)
  }, [valor, ms])
  return demorado
}

// Cuando cambia el orden de una lista, cada elemento se desliza desde donde estaba (FLIP).
export function useReordenAnimado(claves: string) {
  const contenedor = useRef<HTMLElement>(null)
  const antes = useRef(new Map<string, number>())
  useLayoutEffect(() => {
    const hijos = [...(contenedor.current?.children ?? [])] as HTMLElement[]
    const ahora = new Map(hijos.map((h) => [h.dataset.clave ?? '', h.getBoundingClientRect().top]))
    if (!sinMovimiento()) {
      for (const h of hijos) {
        const previo = antes.current.get(h.dataset.clave ?? '')
        const dy = previo === undefined ? 0 : previo - (ahora.get(h.dataset.clave ?? '') ?? 0)
        if (dy) h.animate([{ transform: `translateY(${dy}px)` }, { transform: 'none' }],
          { duration: 420, easing: 'cubic-bezier(.2,.8,.2,1)' })
      }
    }
    antes.current = ahora
  }, [claves])
  return contenedor
}

// Logos armados con iniciales y el color de cada comercio: no se descarga nada de afuera.
const COMERCIOS: [RegExp, string, string, boolean?][] = [
  [/dpec/i, '#f2b705', 'DP', true], [/secheep/i, '#1d4e89', 'SE'], [/aguas/i, '#0096c7', 'AC'],
  [/google/i, '#4285f4', 'G1'], [/movistar/i, '#019df4', 'M'], [/personal/i, '#00a9e0', 'P'],
  [/claro/i, '#da291c', 'C'], [/mercado ?libre/i, '#ffe600', 'ML', true], [/mercado ?pago/i, '#00b1ea', 'MP'],
  [/netflix/i, '#e50914', 'N'], [/youtube/i, '#ff0000', 'YT'], [/spotify/i, '#1db954', 'S'],
  [/disney/i, '#113ccf', 'D+'], [/brubank/i, '#5b3fd0', 'B'], [/\barq\b/i, '#222831', 'AR'],
  [/icloud|apple/i, '#555555', 'A'], [/telecentro/i, '#e4002b', 'T'], [/naranja/i, '#fe5000', 'N'],
]

export function iniciales(nombre: string) {
  const palabras = nombre.replace(/[^\p{L}\p{N} ]/gu, '').split(/\s+/).filter(Boolean)
  return (palabras.length > 1 ? palabras[0][0] + palabras[1][0] : (palabras[0] ?? '?').slice(0, 2)).toUpperCase()
}

export function Logo({ nombre, color, chico }: { nombre: string; color?: string; chico?: boolean }) {
  const conocido = COMERCIOS.find(([re]) => re.test(nombre))
  return (
    <span className={`logo${conocido?.[3] ? ' claro-txt' : ''}${chico ? ' chico' : ''}`}
      style={{ background: conocido?.[1] ?? color ?? 'var(--tinta-3)' }} aria-hidden="true">
      {conocido?.[2] ?? iniciales(nombre)}
    </span>
  )
}

export function Linea({ valores, color }: { valores: number[]; color: string }) {
  const w = 96, h = 28, pad = 5
  if (valores.length < 2) return null
  const min = Math.min(...valores), max = Math.max(...valores)
  const px = (i: number) => pad + (i / (valores.length - 1)) * (w - pad * 2)
  const py = (v: number) => (max === min ? h / 2 : h - pad - ((v - min) / (max - min)) * (h - pad * 2))
  const d = valores.map((v, i) => `${i ? 'L' : 'M'}${px(i)},${py(v)}`).join('')
  const ultimo = valores.length - 1
  return (
    <svg width={w} height={h} aria-hidden="true">
      <path d={d} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={px(ultimo)} cy={py(valores[ultimo])} r={4} fill={color} stroke="var(--sup)" strokeWidth={2} />
    </svg>
  )
}

// Campo de pesos: muestra con puntos de miles y devuelve sólo dígitos.
export function CampoPesos({ id, valor, onCambio, grande, etiqueta, ayuda, sugerencia }: {
  id: string; valor: string; onCambio: (digitos: string) => void; grande?: boolean; etiqueta: string; ayuda?: string
  sugerencia?: string
}) {
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <div className={`entrada${grande ? ' grande' : ''}`}>
        <span className="gris">$</span>
        <input id={id} inputMode="numeric" autoComplete="off" placeholder={sugerencia} value={valor ? Number(valor).toLocaleString('es-AR') : ''}
          onChange={(e) => onCambio(e.target.value.replace(/\D/g, '').slice(0, 12))}
          aria-describedby={ayuda ? `${id}-ayuda` : undefined} />
      </div>
      {ayuda && <span className="ayuda" id={`${id}-ayuda`}>{ayuda}</span>}
    </div>
  )
}

export function Campo({ id, etiqueta, children }: { id: string; etiqueta: string; children: React.ReactNode }) {
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <div className="entrada">{children}</div>
    </div>
  )
}
