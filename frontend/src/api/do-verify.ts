/** 采样校准核验（溶氧采纳回执 / 低氧判定 / 复测）接口封装。 */
import { request } from './client'

export type Row = Record<string, any>

export interface CheckItem {
  项: string
  通过: boolean
  说明: string
}

export interface Reconciliation {
  consistent: boolean
  receipt_no?: string
  sample_no?: string
  used_do_reading?: string
  original_calibration_id?: number
  original_calibration_credential?: string
  correction_credentials?: string[]
  case_status?: string
  case_completed_by?: string | null
  checks: CheckItem[]
}

export interface DoDetail {
  found: boolean
  code: string
  sample_no: string
  sample: Row | null
  receipt: Row | null
  calibration: Row | null
  corrections: Row[]
  case: Row | null
  retest: Row | null
  checks: Row[]
  reconciliation: Reconciliation
  generated_at?: string
}

export interface ActionResult {
  ok: boolean
  message: string
  conflict?: boolean
  created?: boolean
  already_issued?: boolean
  already_exists?: boolean
  entry?: Row | null
  receipt?: Row | null
  case?: Row | null
  retest?: Row | null
  correction?: Row | null
  winner?: { person?: string; entry?: string; at?: string; remark?: string }
  verification?: Row | null
  notified_cases?: string[]
}

async function parseJson<T>(res: Response): Promise<T> {
  const text = await res.text()
  const data = text ? (JSON.parse(text) as T) : ({} as T)
  if (!res.ok) {
    const detail = (data as any)?.detail || (data as any)?.message || `接口返回 ${res.status}`
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return data
}

export function doGet<T>(path: string): Promise<T> {
  return request(path).then(parseJson<T>)
}

export function doPost<T = ActionResult>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  return request(path, { method: 'POST', body: JSON.stringify(body) }).then(parseJson<T>)
}

export const doApi = {
  board: () => doGet<{ counts: Record<string, number>; cases: Row[]; retests: Row[]; receipts: Row[]; corrections: Row[] }>('/api/do-verify/board'),
  instruments: (at?: string) =>
    doGet<{ items: Row[] }>(`/api/do-verify/instruments${at ? `?at=${encodeURIComponent(at)}` : ''}`),
  stations: () => doGet<{ items: Row[] }>('/api/station_register?size=200'),
  samples: () => doGet<{ items: Row[] }>('/api/do-verify/samples'),
  receipts: () => doGet<{ items: Row[] }>('/api/do-verify/receipts'),
  cases: () => doGet<{ items: Row[] }>('/api/do-verify/cases'),
  retests: () => doGet<{ items: Row[] }>('/api/do-verify/retests'),
  detail: (code: string) => doGet<DoDetail>(`/api/do-verify/detail/${encodeURIComponent(code)}`),
  receipt: (code: string) => doGet<{ ok: boolean; receipt: Row }>(`/api/do-verify/receipts/${encodeURIComponent(code)}`),
  registerSample: (values: Record<string, string>) => doPost<ActionResult>('/api/do-verify/samples', values),
  verifySample: (sampleNo: string, operator = '秦精度') =>
    doPost<ActionResult>('/api/do-verify/samples/verify', { sample_no: sampleNo, operator }),
  issueCase: (payload: Record<string, string>) => doPost<ActionResult>('/api/do-verify/cases', payload),
  claimCase: (caseNo: string, payload: Record<string, string>) =>
    doPost<ActionResult>(`/api/do-verify/cases/${encodeURIComponent(caseNo)}/claim`, payload),
  completeCase: (caseNo: string, payload: Record<string, string>) =>
    doPost<ActionResult>(`/api/do-verify/cases/${encodeURIComponent(caseNo)}/complete`, payload),
  deliverCorrection: (payload: Record<string, string>) =>
    doPost<ActionResult>('/api/do-verify/corrections', payload),
  applyRetest: (payload: Record<string, string>) => doPost<ActionResult>('/api/do-verify/retests', payload),
  retestAction: (retestNo: string, payload: Record<string, string>) =>
    doPost<ActionResult>(`/api/do-verify/retests/${encodeURIComponent(retestNo)}/actions`, payload),
  reset: () => doPost<{ ok: boolean; message: string }>('/api/do-verify/dev/reset'),
}

export const ENTRY_ORIGINAL = '原班入口'
export const ENTRY_SUCCESSOR = '接班入口'
export const ENTRY_OPERATOR: Record<string, string> = {
  [ENTRY_ORIGINAL]: '陆澄（原班分析员）',
  [ENTRY_SUCCESSOR]: '李渡（接班值班分析员）',
}
