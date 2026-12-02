import type { Demand, Supply } from '../types'

export type QuoteSnapshot = Pick<Supply, 'id' | 'specs' | 'supplierId' | 'category' | 'price' | 'leadTime'>

export function quoteSnapshot({ id, specs, supplierId, category, price, leadTime }: Supply): QuoteSnapshot {
  return { id, specs, supplierId, category, price, leadTime }
}

export function purchaseKey(demand: Pick<Demand, 'id' | 'buyerId'>, kind: 'plan' | 'decisions') {
  return 'outsea:purchase:v1:' + JSON.stringify([demand.buyerId, demand.id, kind])
}

export type PlanLine = QuoteSnapshot & { qty: number }
export interface PurchasePlan {
  lines: PlanLine[]
  skipped: string[]
  target: number
}
export interface Decision {
  id: string
  from: QuoteSnapshot
  to: QuoteSnapshot
  chosen: string
  reason: string
  purpose: string
  source: { title: string; author: string; url: string; label: string }
}

export function planAmount(plan: PurchasePlan) {
  return plan.lines.reduce((sum, line) => sum + Math.round(line.price * 100) * line.qty, 0) / 100
}

export function sameCategoryQuantities(a: PurchasePlan, b: PurchasePlan) {
  const differences = new Map<string, number>()
  for (const line of a.lines) differences.set(line.category, (differences.get(line.category) ?? 0) + line.qty)
  for (const line of b.lines) differences.set(line.category, (differences.get(line.category) ?? 0) - line.qty)
  return [...differences.values()].every(qty => qty === 0)
}

export function compareLines(a: PurchasePlan, b: PurchasePlan) {
  const before = new Map(a.lines.map(line => [line.id, line]))
  const after = new Map(b.lines.map(line => [line.id, line]))
  return [...new Set([...before.keys(), ...after.keys()])].map(id => ({
    id, a: before.get(id), b: after.get(id),
  }))
}

export function deliveryTransfers(a: PurchasePlan, b: PurchasePlan) {
  const rows = compareLines(a, b)
  const messages: string[] = []
  for (const category of new Set([...a.lines, ...b.lines].map(row => row.category))) {
    const shifts = rows.map(row => {
      const before = row.a?.category === category ? row.a.qty : 0
      const after = row.b?.category === category ? row.b.qty : 0
      return { ...row, diff: after - before }
    })
    const losses = shifts.filter(row => row.diff < 0), gains = shifts.filter(row => row.diff > 0)
    if (losses.length !== 1 || gains.length !== 1 || losses[0].diff + gains[0].diff !== 0) continue
    const from = losses[0].a!, to = gains[0].b!
    messages.push(`${category} 有 ${gains[0].diff} 件从 ${from.id} 转到 ${to.id}，报价交期 ${from.leadTime} → ${to.leadTime} 天。`)
  }
  return messages
}

function isQuote(value: unknown): value is QuoteSnapshot {
  if (!value || typeof value !== 'object') return false
  const q = value as Partial<QuoteSnapshot>
  return [q.id, q.specs, q.category, q.supplierId].every(s => typeof s === 'string') &&
    Number.isFinite(q.price) && Number.isFinite(q.leadTime)
}

export function isPlan(value: unknown): value is PurchasePlan {
  if (!value || typeof value !== 'object') return false
  const p = value as Partial<PurchasePlan>
  return Number.isSafeInteger(p.target) && Array.isArray(p.skipped) && p.skipped.every(s => typeof s === 'string') &&
    Array.isArray(p.lines) && p.lines.every(line => isQuote(line) && Number.isSafeInteger(line.qty))
}

export function isDecision(value: unknown): value is Decision {
  if (!value || typeof value !== 'object') return false
  const d = value as Partial<Decision>
  return isQuote(d.from) && isQuote(d.to) && (d.chosen === d.from.id || d.chosen === d.to.id) &&
    [d.id, d.reason, d.purpose, d.source?.title, d.source?.author, d.source?.label].every(s => typeof s === 'string') &&
    typeof d.source?.url === 'string' && /^https:\/\/(?:www\.|zhuanlan\.)?zhihu\.com\//i.test(d.source.url)
}
