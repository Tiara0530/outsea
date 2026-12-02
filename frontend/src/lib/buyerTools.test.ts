import { assert, describe, it } from 'vitest'
import { compareLines, deliveryTransfers, isDecision, isPlan, planAmount, purchaseKey, sameCategoryQuantities } from './purchasePlan'
import { orderCsv, supplierOrders } from './orderTools'
import type { Connection } from '../types'

const first = { id: 'S003', supplierId: 'c', category: 'CPU', specs: 'i7', price: 320, leadTime: 12, qty: 60 }
const second = { ...first, id: 'S008', supplierId: 'c2', specs: 'i9', price: 480, leadTime: 10, qty: 40 }
const a = { target: 100, skipped: [], lines: [first, second] }
const b = { ...a, lines: [{ ...first, qty: 100 }] }
const order: Connection = {
  id: 'C001', demandId: 'D001', buyerId: 'jia', supplyIds: ['S003', 'S008'], skippedCategories: [],
  status: 'connected', totalAmount: 38400, createdAt: null, paidAt: null, paymentMethod: null, txnNo: null,
  items: [first, second].map((s, i) => ({
    supplyId: s.id, supplierId: s.supplierId, category: i ? '主板' : s.category, specs: i ? '=1+2' : '规格,"中文"\n两行',
    quantity: s.qty, unitPrice: s.price, subtotal: s.price * s.qty,
  })),
}

describe('采购方案与决策卡', () => {
  it('按分配量计算差额，只将转移的 40 件标注为交期变化', () => {
    assert.ok(sameCategoryQuantities(a, b))
    assert.ok(!sameCategoryQuantities(a, { ...b, lines: [] }))
    assert.equal(planAmount(a), 38400)
    assert.equal(planAmount(a) - planAmount(b), 6400)
    assert.deepEqual(deliveryTransfers(a, b), ['CPU 有 40 件从 S008 转到 S003，报价交期 10 → 12 天。'])
    assert.equal(compareLines(a, b)[1].b, undefined)
    assert.deepEqual(deliveryTransfers(a, { ...b, lines: [{ ...first, qty: 90 }] }), [])
  })
  it('保存范围隔离账号与需求，损坏的数据和不合规原文链接无法恢复', () => {
    const key = (buyerId: string, id: string) => purchaseKey({ buyerId, id }, 'plan')
    assert.equal(new Set([key('x', 'D1'), key('y', 'D1'), key('x', 'D2')]).size, 3)
    assert.ok(isPlan(a))
    assert.ok(!isPlan({ lines: [null] }))
    const card = { id: '1', from: first, to: second, chosen: second.id, purpose: '剪辑', reason: '有依据',
      source: { title: '比较', author: '作者', label: '预选原文', url: 'https://zhuanlan.zhihu.com/p/12' } }
    assert.ok(isDecision(card))
    assert.ok(!isDecision({ ...card, source: { ...card.source, url: 'https://zhihu.com.example.org/a' } }))
  })
})

describe('意向单导出与筛选', () => {
  it('导出订单快照、准确总额，并保留中文、引号和换行', () => {
    const csv = orderCsv(order)
    assert.equal(csv.charCodeAt(0), 0xfeff)
    assert.ok(csv.includes('"规格,""中文""\n两行",320,60,19200'))
    assert.ok(csv.includes("\"'=1+2\",480,40,19200"))
    assert.ok(csv.endsWith(',38400\r\n'))
  })
  it('组合筛选只匹配本供应商的条目，并保留原订单供私信定位', () => {
    assert.equal(supplierOrders([order], 'c', ' c001 ', 'connected')[0].mine.length, 1)
    assert.equal(supplierOrders([order], 'c2', '主板', '')[0].order.id, 'C001')
    assert.deepEqual(supplierOrders([order], 'c', '主板', ''), [])
    assert.deepEqual(supplierOrders([order], 'c', 'cpu', 'paid'), [])
    assert.deepEqual(supplierOrders([order], 'unknown', '', ''), [])
  })
})
