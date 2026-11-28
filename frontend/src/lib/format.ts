export function formatMoney(value: number | null | undefined): string {
  const amount = Number(value ?? 0)
  return `¥${(Number.isFinite(amount) ? amount : 0).toLocaleString('zh-CN')}`
}

export function formatClock(iso: string | null | undefined): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

export function statusLabel(status: string): string {
  if (status === 'paid') return '已支付'
  if (status === 'cancelled') return '已取消'
  return '已建连'
}

export function roleLabel(role: string): string {
  return role === 'buyer' ? '需求方' : '供给方'
}
