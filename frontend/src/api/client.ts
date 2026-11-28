import type { Connection, Demand, MatchResult, Supply } from '../types'

const BASE = '/api/v1'

interface Envelope<T> {
  code: number
  message: string
  data: T
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
    ...init,
  })
  const body = (await res.json()) as Envelope<T>
  if (body.code !== 0) throw new Error(body.message || `error ${body.code}`)
  return body.data
}

export const api = {
  listDemands: () => request<Demand[]>('/demands'),
  listSupplies: () => request<Supply[]>('/supplies'),
  listConnections: () => request<Connection[]>('/connections'),
  createDemand: (d: Omit<Demand, 'id'>) =>
    request<Demand>('/demands', { method: 'POST', body: JSON.stringify(d) }),
  createSupply: (s: Omit<Supply, 'id'>) =>
    request<Supply>('/supplies', { method: 'POST', body: JSON.stringify(s) }),
  matchDemand: (id: string) => request<MatchResult>(`/match/${id}`),
  createConnection: (c: { demandId: string; supplyIds: string[] }) =>
    request<Connection>('/connections', { method: 'POST', body: JSON.stringify(c) }),
}
