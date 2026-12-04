import type { Demand } from '../types'

export interface DemandForm {
  product: string
  quantity: string
  budget: string
  deadline: string
  deliveryAddress: string
  rows: Array<{ category: string; spec: string }>
}

export function draftKey(buyer: string, demand: string | null) {
  return 'outsea:draft:v2:' + JSON.stringify([buyer, demand])
}

export function initialForm(demand: Demand): DemandForm {
  return {
    product: demand.product, quantity: String(demand.quantity), budget: String(demand.budget),
    deadline: demand.deadline, deliveryAddress: demand.deliveryAddress,
    rows: Object.entries(demand.components).map(([category, spec]) => ({ category, spec })),
  }
}

export function blankForm(): DemandForm {
  return {
    product: '', quantity: '', budget: '', deadline: '', deliveryAddress: '',
    rows: [{ category: '', spec: '' }],
  }
}

export function readDraft(key: string): DemandForm | null {
  try {
    const form = JSON.parse(localStorage.getItem(key) ?? 'null')
    if (!form || !['product', 'quantity', 'budget', 'deadline', 'deliveryAddress'].every(k => typeof form[k] === 'string')
        || !Array.isArray(form.rows) || !form.rows.every((r: DemandForm['rows'][number]) => r && typeof r.category === 'string' && typeof r.spec === 'string')) return null
    return form
  } catch { return null }
}
