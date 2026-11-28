export interface Demand {
  id: string
  buyerId: string
  product: string
  components: Record<string, string>
  quantity: number
  deliveryAddress: string
  budget: number
  deadline: string
}

export interface Supply {
  id: string
  supplierId: string
  category: string
  specs: string
  origin: string
  price: number
  moq: number
  stock: number
  leadTime: number
}

export interface MatchItem {
  supply: Supply
  score: number
  dimensions: {
    cost: number
    profit: number
    efficiency: number
    compatibility: number
  }
  reasons: string[]
  excluded: boolean
}

export interface MatchResult {
  matches_by_category: Record<string, MatchItem[]>
  recommendedGroup: string[]
}

export interface Connection {
  id: string
  demandId: string
  supplyIds: string[]
  status: string
  skippedCategories?: string[]
}

export type Role = 'buyer' | 'supplier'

export interface User {
  id: string
  name: string
  role: Role
  detail: string
}

export interface Message {
  senderId: string
  text: string
  at: string
}

export interface ThreadRef {
  connectionId: string
  supplierId: string
}

export function threadKey(ref: ThreadRef): string {
  return `${ref.connectionId}:${ref.supplierId}`
}
