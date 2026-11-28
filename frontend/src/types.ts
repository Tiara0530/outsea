export type Role = 'buyer' | 'supplier'

export interface User {
  id: string
  account: string
  name: string
  role: Role
  detail: string
}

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
  status?: string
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

export interface ConnectionItem {
  supplyId: string
  supplierId: string
  category: string
  specs: string
  unitPrice: number
  quantity: number
  subtotal: number
}

export type ConnectionStatus = 'connected' | 'paid' | 'cancelled'

export interface Connection {
  id: string
  demandId: string
  buyerId: string
  supplyIds: string[]
  skippedCategories: string[]
  status: ConnectionStatus
  totalAmount: number
  items: ConnectionItem[]
  createdAt: string | null
  paidAt: string | null
  paymentMethod: string | null
  txnNo: string | null
}

export interface Message {
  id: string
  conversationId: string
  seq: number
  senderId: string
  text: string
  at: string | null
}

export interface Conversation {
  id: string
  connectionId: string
  demandId: string
  buyerId: string
  supplierId: string
  categories: string[]
  unreadCount: number
  lastMessage: Message | null
  updatedAt: string | null
}

export interface ThreadRef {
  connectionId: string
  supplierId: string
}

export function threadKey(ref: ThreadRef): string {
  return `${ref.connectionId}:${ref.supplierId}`
}
