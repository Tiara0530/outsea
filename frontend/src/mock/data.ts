import type { Demand, User } from '../types'

// 演示账号列表仅用于登录页快捷填充；真实校验在后端 /auth/login。
export const USERS: User[] = [
  { id: 'jia', account: 'jia', name: '甲', role: 'buyer', detail: '需求方 · 采购主机' },
  { id: 'a', account: 'a', name: '供应商 a', role: 'supplier', detail: '主板 · 深圳' },
  { id: 'b', account: 'b', name: '供应商 b', role: 'supplier', detail: '显卡 · 东莞' },
  { id: 'c', account: 'c', name: '供应商 c', role: 'supplier', detail: 'CPU · 上海' },
  { id: 'd', account: 'd', name: '供应商 d', role: 'supplier', detail: '电源 · 广州' },
  { id: 'e', account: 'e', name: '供应商 e', role: 'supplier', detail: '内存 · 深圳' },
  { id: 'f', account: 'f', name: '供应商 f', role: 'supplier', detail: 'CPU · 苏州' },
]

// 需求发布表单的预填演示数据（真实需求由后端生成）。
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
