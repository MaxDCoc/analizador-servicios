// Tipos de la API local y formato de montos y fechas. Los montos llegan como texto (Decimal en Python).

export type Categoria =
  | 'agua' | 'luz' | 'gas' | 'internet' | 'celular' | 'streaming' | 'almacenamiento' | 'otro'

// Orden fijo: también es el orden de apilado del gráfico (los pares vecinos están validados para daltonismo).
export const CATEGORIAS: Categoria[] = [
  'agua', 'luz', 'gas', 'internet', 'celular', 'streaming', 'almacenamiento', 'otro',
]

export const NOMBRE_CATEGORIA: Record<Categoria, string> = {
  agua: 'Agua', luz: 'Luz', gas: 'Gas', internet: 'Internet', celular: 'Celular',
  streaming: 'Streaming', almacenamiento: 'Almacenamiento', otro: 'Otros',
}

export interface Servicio {
  id: number
  categoria: Categoria
  proveedor: string
  cuenta: string | null
  ultimo_monto: string | null
  ultima_fecha: string | null
  facturas: number
  pagos: number
}

export interface Mes {
  mes: string // AAAA-MM
  por_categoria: Partial<Record<Categoria, string>>
  total: string
}

export interface Hallazgo {
  id: number
  tipo: string
  gravedad: 'para_revisar' | 'probable_error'
  descripcion: string
  estado: 'nuevo' | 'revisado' | 'descartado'
}

export interface Pago { fecha: string; monto: string; moneda: string; medio: string }
export interface Factura { periodo_hasta: string; total: string }
export interface Historial { facturas: Factura[]; pagos: Pago[] }

export type Aumento =
  | { tipo: 'factura'; anterior_total: string; actual_total: string; diferencia: string;
      componentes: Record<string, string>; conceptos_nuevos: { descripcion: string; monto: string }[] }
  | { tipo: 'pago'; anterior: string; actual: string; diferencia: string;
      efecto_precio: string; efecto_tipo_cambio: string }
  | { tipo: 'sin_comparacion'; motivo: string }

export interface ResultadoCarga {
  ruta: string
  estado: 'cargado' | 'ya_cargado' | 'sin_lector' | 'error'
  facturas: number
  pagos: number
  dudas: { campo: string; motivo: string }[]
}

async function pedir<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init)
  const cuerpo = await r.json()
  if (!r.ok) throw new Error(cuerpo.error ?? `La API respondió ${r.status}`)
  return cuerpo as T
}

export const api = {
  servicios: () => pedir<{ servicios: Servicio[] }>('/api/servicios').then((r) => r.servicios),
  meses: () => pedir<{ meses: Mes[] }>('/api/meses').then((r) => r.meses),
  hallazgos: () => pedir<{ hallazgos: Hallazgo[] }>('/api/hallazgos').then((r) => r.hallazgos),
  historial: (id: number) => pedir<Historial>(`/api/servicios/${id}`),
  aumento: (id: number) => pedir<Aumento>(`/api/servicios/${id}/aumento`),
  marcar: (id: number, estado: Hallazgo['estado']) =>
    pedir(`/api/hallazgos/${id}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ estado }),
    }),
  subir: (archivos: File[]) => {
    const fd = new FormData()
    archivos.forEach((a) => fd.append('archivos', a))
    return pedir<{ resultados: ResultadoCarga[] }>('/api/documentos', { method: 'POST', body: fd })
      .then((r) => r.resultados)
  },
}

const PESOS = new Intl.NumberFormat('es-AR', { style: 'currency', currency: 'ARS', maximumFractionDigits: 0 })
const PESOS_CORTO = new Intl.NumberFormat('es-AR', { notation: 'compact', maximumFractionDigits: 0 })

export const pesos = (n: number) => PESOS.format(n)
export const pesosCorto = (n: number) => `$${PESOS_CORTO.format(n)}`
// El signo y el monto no se separan al cortar la línea (U+2060 y espacio duro).
export const conSigno = (n: number) =>
  (n > 0 ? '+⁠' : n < 0 ? '−⁠' : '') + PESOS.format(Math.abs(n)).replace(' ', ' ')

const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre',
  'octubre', 'noviembre', 'diciembre']

export const nombreMes = (aaaamm: string) => MESES[Number(aaaamm.slice(5, 7)) - 1]
export const mesCorto = (aaaamm: string) => nombreMes(aaaamm).slice(0, 3)
export const fechaCorta = (iso: string) => `${Number(iso.slice(8, 10))} ${mesCorto(iso)}`
