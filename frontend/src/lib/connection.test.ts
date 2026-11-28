import { describe, expect, it } from 'vitest'
import { connectionTotal, itemsOfSupplier, sumSubtotals } from './connection'
import type { ConnectionItem } from '../types'

const items: ConnectionItem[] = [
  { supplyId: 'S001', supplierId: 'a', category: '主板', specs: 'ATX B760', unitPrice: 150, quantity: 100, subtotal: 15000 },
  { supplyId: 'S002', supplierId: 'b', category: '显卡', specs: 'RTX 4060 8G', unitPrice: 280, quantity: 100, subtotal: 28000 },
  { supplyId: 'S005', supplierId: 'e', category: '内存', specs: 'DDR5 32G', unitPrice: 90, quantity: 100, subtotal: 9000 },
]

describe('sumSubtotals', () => {
  it('sums snapshot subtotals', () => {
    expect(sumSubtotals(items)).toBe(52000)
    expect(sumSubtotals([])).toBe(0)
  })
})

describe('connectionTotal', () => {
  it('prefers item snapshots over the stored total', () => {
    expect(connectionTotal({ items, totalAmount: 1 })).toBe(52000)
  })

  it('falls back to totalAmount when there are no items', () => {
    expect(connectionTotal({ items: [], totalAmount: 999 })).toBe(999)
  })
})

describe('itemsOfSupplier', () => {
  it('keeps only the given supplier rows', () => {
    expect(itemsOfSupplier(items, 'b').map((item) => item.supplyId)).toEqual(['S002'])
    expect(itemsOfSupplier(items, 'z')).toEqual([])
  })
})
