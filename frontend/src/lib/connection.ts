import type { Connection, ConnectionItem } from '../types'

export function sumSubtotals(items: ConnectionItem[]): number {
  return items.reduce((sum, item) => sum + (Number(item.subtotal) || 0), 0)
}

export function connectionTotal(
  connection: Pick<Connection, 'items' | 'totalAmount'>,
): number {
  const fromItems = sumSubtotals(connection.items || [])
  return fromItems > 0 ? fromItems : Number(connection.totalAmount || 0)
}

export function itemsOfSupplier(
  items: ConnectionItem[],
  supplierId: string,
): ConnectionItem[] {
  return items.filter((item) => item.supplierId === supplierId)
}
