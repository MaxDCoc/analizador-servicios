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

// ------------------------------------------------------------------ deudas

export type TipoDeuda = 'tarjeta' | 'prestamo' | 'otra'
export type Metodo = 'avalancha' | 'bola_de_nieve'

export interface Deuda {
  id: number
  nombre: string
  tipo: TipoDeuda
  saldo: string
  tna: string | null
  tem: string | null
  tasa_origen: 'resumen' | 'persona' | 'estimada' | null
  pago_minimo: string | null
  cuota: string | null
  cuotas_restantes: number | null
  dia_vencimiento: number | null
  tna_punitoria: string | null
  origen: 'resumen' | 'manual'
  acreedor: string | null
  actualizada: string | null
  pagada: string | null
  tasa_en_criollo: string | null
}

export interface Progreso { cerradas: number; total: number; debes: string }

export interface ResumenPlan { termina: boolean; meses: number | null; fecha_fin: string | null; intereses: string }

export interface CierreDeuda { id: number; nombre: string; orden: number; mes: number | null; fecha: string | null; intereses: string }

export interface Plan {
  metodo: Metodo
  monto_mensual: string
  termina: boolean
  meses: number | null
  fecha_fin: string | null
  intereses: string
  deudas: CierreDeuda[]
  meses_fechas: string[]
  serie: string[][]
  comparacion: Record<Metodo | 'solo_minimos', ResumenPlan>
  necesario_para_que_baje: string | null
  aviso: string
}

export interface NoAlcanza { monto_mensual: string; minimos: string; falta: string; prioridad: string[]; aviso: string }

interface RespuestaPlanBase {
  monto_origen: 'persona' | 'presupuesto'
  sin_colchon: boolean
  aviso: string
  seguido: { metodo: Metodo; monto: string; fecha_fin: string | null } | null
}
export type RespuestaPlan =
  | (RespuestaPlanBase & { tipo: 'plan'; plan: Plan })
  | (RespuestaPlanBase & { tipo: 'no_alcanza'; no_alcanza: NoAlcanza; consejos: string[] })

export interface GastoFijo { descripcion: string; monto: string; origen: string; esencial: boolean; excluido: boolean; servicio_id: number | null }
export interface GastoPresupuesto { id: number; descripcion: string; monto: string; esencial: boolean }
export interface Presupuesto {
  ingreso: string | null
  fijos: GastoFijo[]
  total_fijos: string
  agregados: GastoPresupuesto[]
  total_agregados: string
  colchon: string
  meta_colchon: string
  disponible: string | null
}

export interface QuePasaSi { antes: ResumenPlan; despues: ResumenPlan; meses_menos: number | null; intereses_menos: string }
export interface Suscripcion extends QuePasaSi { servicio: string; servicio_id: number; por_mes: string }

export interface Vencimiento {
  fecha: string
  que: string
  tipo: 'deuda' | 'servicio'
  monto: string
  estimado: boolean
  detalle: string
  deuda_id?: number
  servicio_id?: number
}

export interface NuevaDeuda {
  nombre: string
  tipo: TipoDeuda
  saldo: string
  tna?: string
  pago_minimo?: string
  cuota?: string
  dia_vencimiento?: number
}

export const URL_RESPALDO = '/api/respaldo'

async function pedir<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init)
  const cuerpo = await r.json().catch(() => ({}))
  if (!r.ok) {
    const detalle = Array.isArray(cuerpo.detail) ? 'Revisá los datos que escribiste.' : cuerpo.detail
    throw new Error(cuerpo.error ?? detalle ?? `La API respondió ${r.status}`)
  }
  return cuerpo as T
}

const json = (method: string, cuerpo: unknown): RequestInit => ({
  method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo),
})

const consulta = (params: Record<string, string | number | undefined>) =>
  new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== '')
    .map(([k, v]) => [k, String(v)])).toString()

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

  modo: () => pedir<{ demo: boolean }>('/api/modo'),
  restaurar: (archivo: File) => {
    const fd = new FormData()
    fd.append('archivo', archivo)
    return pedir<{ restaurado: boolean }>(URL_RESPALDO, { method: 'POST', body: fd })
  },

  deudas: () => pedir<{ deudas: Deuda[]; progreso: Progreso }>('/api/deudas'),
  agregarDeuda: (d: NuevaDeuda) => pedir<Deuda>('/api/deudas', json('POST', d)),
  editarDeuda: (id: number, cambios: Partial<NuevaDeuda>) => pedir<Deuda>(`/api/deudas/${id}`, json('PATCH', cambios)),
  borrarDeuda: (id: number) => pedir(`/api/deudas/${id}`, { method: 'DELETE' }),
  pagada: (id: number, pagada: boolean) =>
    pedir<{ deudas: Deuda[]; progreso: Progreso }>(`/api/deudas/${id}/pagada`, json('POST', { pagada })),
  carta: (id: number, cuota?: string) => pedir<{ carta: string }>(`/api/deudas/${id}/carta?${consulta({ cuota })}`),
  avisos: () => pedir<{ avisos: Hallazgo[] }>('/api/deudas/avisos', { method: 'POST' }),

  presupuesto: () => pedir<Presupuesto>('/api/presupuesto'),
  configurar: (c: { ingreso_mensual?: string; colchon_mensual?: string; colchon_por_defecto?: boolean }) =>
    pedir<Presupuesto>('/api/presupuesto', json('PUT', c)),
  agregarGasto: (g: { descripcion: string; monto: string; esencial: boolean }) =>
    pedir<GastoPresupuesto>('/api/presupuesto/gastos', json('POST', g)),
  quitarGasto: (id: number) => pedir(`/api/presupuesto/gastos/${id}`, { method: 'DELETE' }),

  plan: (monto: string | undefined, metodo: Metodo, senal?: AbortSignal) =>
    pedir<RespuestaPlan>(`/api/plan?${consulta({ monto_mensual: monto, metodo_pago: metodo })}`, { signal: senal }),
  seguir: (monto: string, metodo: Metodo) =>
    pedir<{ guardado: boolean; fecha_fin: string | null }>('/api/plan', json('POST', { monto, metodo })),
  quePasaSi: (monto: string, metodo: Metodo, pagoUnico: string, extraMensual: string, senal?: AbortSignal) =>
    pedir<QuePasaSi>(`/api/plan/que_pasa_si?${consulta({
      monto_mensual: monto, metodo_pago: metodo, pago_unico: pagoUnico || '0', extra_mensual: extraMensual || '0',
    })}`, { signal: senal }),
  suscripciones: (monto: string, metodo: Metodo) =>
    pedir<{ suscripciones: Suscripcion[] }>(`/api/plan/suscripciones?${consulta({ monto_mensual: monto, metodo_pago: metodo })}`)
      .then((r) => r.suscripciones),
  vencimientos: (dias = 15) =>
    pedir<{ vencimientos: Vencimiento[] }>(`/api/vencimientos?dias=${dias}`).then((r) => r.vencimientos),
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

const MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
export const mesDeFecha = (iso: string) => `${MESES[Number(iso.slice(5, 7)) - 1]} de ${iso.slice(0, 4)}`
export const mesCortoDeFecha = (iso: string) => MESES_CORTOS[Number(iso.slice(5, 7)) - 1]
export const diaDeFecha = (iso: string) => Number(iso.slice(8, 10))

// "70.000" o "70000" a "70000" para la API; vacío si no hay número.
export const soloDigitos = (texto: string) => texto.replace(/\D/g, '')
export const conPuntos = (digitos: string) => (digitos ? Number(digitos).toLocaleString('es-AR') : '')

// La tasa anual como porcentaje legible: 0.83 → "83%".
export const porcentaje = (tna: string | null) =>
  tna === null ? null : `${(Number(tna) * 100).toLocaleString('es-AR', { maximumFractionDigits: 2 })}%`
