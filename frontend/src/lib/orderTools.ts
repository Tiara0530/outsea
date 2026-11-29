import { connectionTotal, itemsOfSupplier } from './connection'
import type { Connection, ConnectionStatus } from '../types'

export function supplierOrders(orders: Connection[], supplier: string, query: string, status: ConnectionStatus | '') {
  const term = query.trim().toLocaleLowerCase()
  return orders.flatMap(order => {
    if (status && order.status !== status) return []
    const mine = itemsOfSupplier(order.items ?? [], supplier)
    const matches = order.id.toLocaleLowerCase().includes(term) ||
      mine.some(item => item.category.toLocaleLowerCase().includes(term))
    return mine.length && matches ? [{ order, mine }] : []
  })
}

function csvCell(value: string | number) {
  if (typeof value === 'number') return String(value)
  const safe = /^\s*[=+@\-]/.test(value) || /^[\t\r\n]/.test(value) ? "'" + value : value
  return '"' + safe.replace(/"/g, '""') + '"'
}

export function orderCsv(order: Connection) {
  const rows: Array<Array<string | number>> = [
    ['意向单号', '供应商', '报价编号', '品类', '规格', '确认单价（元）', '数量', '小计（元）'],
    ...(order.items ?? []).map(item => [order.id, item.supplierId, item.supplyId, item.category, item.specs,
      item.unitPrice, item.quantity, item.subtotal]),
    [order.id, '', '', '', '整单合计', '', '', Math.round(connectionTotal(order) * 100) / 100],
  ]
  return '\uFEFF' + rows.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}

export function downloadOrder(order: Connection) {
  const blob = new Blob([orderCsv(order)], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = '意向单-' + order.id + '.csv'
  document.body.appendChild(link)
  try { link.click() } finally {
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
}
