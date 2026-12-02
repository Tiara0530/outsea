import type { MatchResult, Supply } from '../types'
import { formatMoney } from './format'

export type Quantities = Record<string, number>

export function allocate(result: MatchResult, ids: string[], quantity: number, previous: Quantities = {}, rebalance = false): Quantities {
  const next: Quantities = {}
  for (const offers of Object.values(result.matches_by_category)) {
    const chosen = offers.filter(item => ids.includes(item.supply.id))
    const changed = offers.some(({ supply }) => (supply.id in previous) !== ids.includes(supply.id))
    chosen.forEach(({ supply }, i) => {
      next[supply.id] = supply.id in previous && !(rebalance && changed)
        ? previous[supply.id] : Math.floor(quantity / chosen.length) + Number(i < quantity % chosen.length)
    })
  }
  return next
}

export function splitIssues(result: MatchResult, quantities: Quantities, target: number): string[] {
  const issues: string[] = []
  for (const [category, offers] of Object.entries(result.matches_by_category)) {
    const chosen = offers.filter(({ supply }) => supply.id in quantities)
    if (!chosen.length) continue
    let total = 0
    for (const { supply } of chosen) {
      const qty = quantities[supply.id]
      total += qty
      if (!Number.isSafeInteger(qty) || qty < Math.max(1, supply.moq) || qty > supply.stock)
        issues.push(`${supply.id} 分配量须为正整数，起订 ${supply.moq} 件，库存 ${supply.stock} 件。`)
    }
    if (total !== target) issues.push(`${category} 已分配 ${total} / ${target} 件。`)
  }
  return issues
}

export function changedQuotes(before: MatchResult, after: MatchResult): string[] {
  const index = (r: MatchResult) => new Map(Object.values(r.matches_by_category).flat().map(item => [item.supply.id, item]))
  const old = index(before)
  const current = index(after)
  const changes: string[] = []
  for (const id of new Set([...old.keys(), ...current.keys()])) {
    const a = old.get(id), b = current.get(id)
    const supply = (b ?? a)!.supply
    const label = `${supply.category} · ${id}`
    if ((!a || a.excluded) && b && !b.excluded) changes.push(`${label} 新增可选`)
    if (a && !a.excluded && (!b || b.excluded)) changes.push(`${label} ${b ? '已不符合规格' : '已移出匹配结果'}`)
    if (!a || !b || b.excluded) continue
    const details = []
    if (a.supply.price !== b.supply.price) details.push(`单价 ${formatMoney(a.supply.price)} → ${formatMoney(b.supply.price)}`)
    if (a.supply.leadTime !== b.supply.leadTime) details.push(`交期 ${a.supply.leadTime} → ${b.supply.leadTime} 天`)
    if (details.length) changes.push(`${label} ${details.join('，')}`)
  }
  return changes
}

export function savingsOptions(result: MatchResult, quantities: Quantities) {
  const options: Array<{ from: Supply; to: Supply; qty: number; saving: number; delay: number }> = []
  for (const offers of Object.values(result.matches_by_category)) {
    for (const { supply: from } of offers.filter(item => item.supply.id in quantities)) {
      const qty = quantities[from.id]
      if (!Number.isSafeInteger(qty) || qty < 1) continue
      for (const { supply: to, excluded } of offers) {
        const combined = qty + (quantities[to.id] ?? 0)
        const saving = (Math.round(from.price * 100) - Math.round(to.price * 100)) * qty
        if (!excluded && saving > 0 && combined >= to.moq && combined <= to.stock)
          options.push({ from, to, qty, saving: saving / 100, delay: to.leadTime - from.leadTime })
      }
    }
  }
  return options.sort((a, b) => b.saving - a.saving || a.delay - b.delay)
}
