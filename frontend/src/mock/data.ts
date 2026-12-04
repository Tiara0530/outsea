import type { Demand, User } from '../types'

// 演示账号的对外名称。页面上的供应商标识统一用公司名，账号 ID 只作技术标识。
export const PARTY_NAMES: Record<string, string> = {
  jia: '远航智能科技',
  a: '深圳华芯源科技', a2: '东莞联创电路',
  b: '东莞锐驰电子', b2: '深圳鹏程显卡',
  c: '上海芯合微电子', c2: '上海鼎芯电子',
  d: '广州恒动电源', d2: '广州粤能电源',
  e: '深圳宏存科技', e2: '深圳深存科技',
  f: '苏州芯联微电子',
}

export function partyName(id: string): string {
  return PARTY_NAMES[id] || id
}

export function supplierLabel(id: string): string {
  return PARTY_NAMES[id] || `供应商 ${id}`
}

// 演示账号列表仅用于登录页快捷填充；真实校验在后端 /auth/login。
export const USERS: User[] = [
  { id: 'jia', account: 'jia', name: '远航智能科技', role: 'buyer', detail: '需求方 · 智能硬件品牌' },
  { id: 'a', account: 'a', name: '深圳华芯源科技', role: 'supplier', detail: '主板 · 深圳' },
  { id: 'b', account: 'b', name: '东莞锐驰电子', role: 'supplier', detail: '显卡 · 东莞' },
  { id: 'c', account: 'c', name: '上海芯合微电子', role: 'supplier', detail: 'CPU · 上海' },
  { id: 'd', account: 'd', name: '广州恒动电源', role: 'supplier', detail: '电源 · 广州' },
  { id: 'e', account: 'e', name: '深圳宏存科技', role: 'supplier', detail: '内存 · 深圳' },
  { id: 'f', account: 'f', name: '苏州芯联微电子', role: 'supplier', detail: 'CPU · 苏州' },
]

// 新建需求从空白开始；演示案例由用户点「展示演示案例」显式填入。
export const BLANK_DEMAND: Demand = {
  id: '',
  buyerId: '',
  product: '',
  components: {},
  quantity: 0,
  deliveryAddress: '',
  budget: 0,
  deadline: '',
}

// 需求发布表单的演示数据（仅用户点击「展示演示案例」时填入）。
export const DEMAND_JIA: Demand = {
  id: 'D001',
  buyerId: 'jia',
  product: '主机',
  components: {
    主板: 'ATX',
    显卡: 'RTX 4060',
    CPU: 'LGA1700',
    电源: '750W',
    内存: 'DDR5',
  },
  quantity: 100,
  deliveryAddress: '德国柏林',
  budget: 50000,
  deadline: '2026-12-20',
}
