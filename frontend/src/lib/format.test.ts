import { describe, expect, it } from 'vitest'
import { formatClock, formatMoney, roleLabel, statusLabel } from './format'

describe('formatMoney', () => {
  it('formats amounts with thousand separators', () => {
    expect(formatMoney(52000)).toBe('¥52,000')
    expect(formatMoney(0)).toBe('¥0')
    expect(formatMoney(199.5)).toBe('¥199.5')
  })

  it('falls back to zero for missing values', () => {
    expect(formatMoney(null)).toBe('¥0')
    expect(formatMoney(undefined)).toBe('¥0')
    expect(formatMoney(Number.NaN)).toBe('¥0')
  })
})

describe('formatClock', () => {
  it('returns HH:mm for valid ISO timestamps', () => {
    expect(formatClock('2026-11-29T02:15:00Z')).toMatch(/^\d{1,2}:\d{2}$/)
  })

  it('returns empty string for invalid input', () => {
    expect(formatClock(null)).toBe('')
    expect(formatClock(undefined)).toBe('')
    expect(formatClock('not-a-date')).toBe('')
  })
})

describe('label helpers', () => {
  it('maps connection status to Chinese label', () => {
    expect(statusLabel('paid')).toBe('已支付')
    expect(statusLabel('connected')).toBe('已建连')
    expect(statusLabel('cancelled')).toBe('已取消')
  })

  it('maps role to Chinese label', () => {
    expect(roleLabel('buyer')).toBe('需求方')
    expect(roleLabel('supplier')).toBe('供给方')
  })
})
