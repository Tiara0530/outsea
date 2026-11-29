import type { Supply } from '../types'

const normalize = (text: string) => text.normalize('NFKC').toUpperCase().replace(/\s+/g, ' ').trim()

// A model number is stronger evidence than a shared socket, wattage or memory size.
function model(spec: string) {
  return normalize(spec).match(/\b(?:I[3579][- ]\d{4,5}[A-Z]*|RTX\s*\d{4}(?:\s*TI)?(?:\s*SUPER)?)\b/)?.[0].replace(/[ -]/g, '')
}

export function comparisonLabel(from: Supply, to: Supply) {
  const a = model(from.specs), b = model(to.specs)
  if (a && b && a !== b) return '不同型号替代'
  if (normalize(from.specs) === normalize(to.specs)) return a ? '同型号比价' : '报价规格一致'
  return '规格有差异，需核对版本'
}

export function referenceQuery(from: Supply, to: Supply, purpose: string) {
  return [...new Set([from.category.slice(0, 24), from.specs.slice(0, 54), to.specs.slice(0, 54), purpose.trim().slice(0, 80)])]
    .filter(Boolean).join(' ')
}

export function mentionsBoth(text: string, from: Supply, to: Supply) {
  const models = [model(from.specs), model(to.specs)]
  const tokens = normalize(text).match(/\b(?:I[3579][- ]\d{4,5}[A-Z]*|RTX\s*\d{4}(?:\s*TI)?(?:\s*SUPER)?)\b/g) ?? []
  const identifiers = tokens.map(token => token.replace(/[ -]/g, ''))
  return models.every(id => id !== undefined && identifiers.includes(id))
}

export function curatedReference(from: Supply, to: Supply) {
  const pair = [model(from.specs), model(to.specs)].sort().join('/')
  if (pair !== 'I713700/I913900') return null
  return {
    title: '618主板怎么选？华硕全平台导购，一篇帮你理清头绪',
    author: '硬派偏执狂',
    excerpt: '文章讨论 LGA1700 平台的主板供电搭配，涉及带 K 后缀的型号。可用于核对整机搭配，两款非 K 处理器在具体软件中的表现仍需单独确认。',
    url: 'https://zhuanlan.zhihu.com/p/2047230888426092246',
  }
}
