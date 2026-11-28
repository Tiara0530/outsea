import type { Demand, MatchItem, MatchResult, Supply } from '../types'

// 与 backend/matching.py 同一套规则的演示模拟：兼容性硬门槛 + 成本/利润/效率打分
const WEIGHTS = { cost: 0.45, profit: 0.2, efficiency: 0.35 }

function daysUntil(dateStr: string): number {
  const t = Date.parse(dateStr)
  if (Number.isNaN(t)) return 30
  return Math.floor((t - Date.now()) / 86400000)
}

function normalizeHigherIsBetter(vals: number[]): number[] {
  const mn = Math.min(...vals)
  const mx = Math.max(...vals)
  if (mx === mn) return vals.map(() => 1)
  return vals.map((v) => Math.round(((mx - v) / (mx - mn)) * 10000) / 10000)
}

function compatible(required: string, specs: string): boolean {
  if (!required) return true
  const reqTokens = new Set(required.toLowerCase().split(/\s+/).filter(Boolean))
  const specTokens = new Set(specs.toLowerCase().split(/\s+/).filter(Boolean))
  return [...reqTokens].every((t) => specTokens.has(t))
}

interface Raw {
  costRaw: number
  profitRaw: number
  efficiency: number
  compatible: boolean
  leadOk: boolean
  moqOk: boolean
}

function raw(demand: Demand, supply: Supply): Raw {
  const quantity = demand.quantity || 1
  const price = supply.price || 0
  const budget = demand.budget || 1
  const leadTime = supply.leadTime ?? 30
  const days = daysUntil(demand.deadline)
  const required = demand.components[supply.category] || ''
  const leadOk = leadTime <= Math.max(days, 0)
  const moqOk = (supply.moq || 0) <= quantity
  return {
    costRaw: price * quantity,
    profitRaw: (price * quantity) / budget,
    efficiency: ((leadOk ? 1 : 0) + (moqOk ? 1 : 0)) / 2,
    compatible: compatible(required, supply.specs || ''),
    leadOk,
    moqOk,
  }
}

function reasons(s: Supply, r: Raw): string[] {
  return [
    '规格匹配',
    '交期' + (r.leadOk ? '满足' : '偏长'),
    'MOQ' + (r.moqOk ? '满足' : '不满足'),
    '单价' + s.price,
  ]
}

export function match(demand: Demand, supplies: Supply[]): MatchResult {
  const byCat = new Map<string, Supply[]>()
  for (const s of supplies) {
    const list = byCat.get(s.category) || []
    list.push(s)
    byCat.set(s.category, list)
  }

  const matchesByCategory: Record<string, MatchItem[]> = {}
  const recommended: string[] = []

  for (const cat of Object.keys(demand.components)) {
    const cands = byCat.get(cat) || []
    if (!cands.length) {
      matchesByCategory[cat] = []
      continue
    }

    const compat: Array<[Supply, Raw]> = []
    const excluded: Array<[Supply, Raw]> = []
    for (const s of cands) {
      const r = raw(demand, s)
      ;(r.compatible ? compat : excluded).push([s, r])
    }

    const ranked: MatchItem[] = []
    if (compat.length) {
      const costN = normalizeHigherIsBetter(compat.map(([, r]) => r.costRaw))
      const profitN = normalizeHigherIsBetter(compat.map(([, r]) => r.profitRaw))
      compat.forEach(([s, r], i) => {
        const dimensions = {
          cost: costN[i],
          profit: profitN[i],
          efficiency: Math.round(r.efficiency * 100) / 100,
          compatibility: 1,
        }
        const score =
          WEIGHTS.cost * dimensions.cost +
          WEIGHTS.profit * dimensions.profit +
          WEIGHTS.efficiency * dimensions.efficiency
        ranked.push({
          supply: s,
          score: Math.round(score * 1000) / 1000,
          dimensions,
          reasons: reasons(s, r),
          excluded: false,
        })
      })
      ranked.sort((a, b) => b.score - a.score || a.supply.price - b.supply.price)
    }

    for (const [s, r] of excluded) {
      ranked.push({
        supply: s,
        score: 0,
        dimensions: { cost: 0, profit: 0, efficiency: Math.round(r.efficiency * 100) / 100, compatibility: 0 },
        reasons: ['规格不匹配，已排除'],
        excluded: true,
      })
    }

    matchesByCategory[cat] = ranked
    if (ranked.length && !ranked[0].excluded) {
      recommended.push(ranked[0].supply.id)
    }
  }

  return { matches_by_category: matchesByCategory, recommendedGroup: recommended }
}
