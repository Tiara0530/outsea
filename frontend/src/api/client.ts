import type { Connection, Conversation, Demand, MatchResult, Message, Supply, User } from '../types'
import type { Capability, FactoryAnalysis, FactoryInquiry, FactoryOrder, FactoryQuote } from '../sourcing'

const BASE = '/api/v1'

interface Envelope<T> {
  code: number
  message: string
  requestId: string
  data: T
}

export class ApiError extends Error {
  readonly code: number

  constructor(code: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.code = code
  }
}

export const SESSION_EXPIRED = 'outsea:session-expired'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(BASE + path, {
      credentials: 'include',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      ...init,
    })
  } catch {
    throw new ApiError(50001, '无法连接后端，请确认服务已启动')
  }

  let body: Envelope<T>
  try {
    body = (await response.json()) as Envelope<T>
  } catch {
    throw new ApiError(50001, `后端响应异常（HTTP ${response.status}）`)
  }
  if (!body || body.code !== 0) {
    if (body?.code === 40101 && !path.startsWith('/auth/') && typeof window !== 'undefined') {
      window.dispatchEvent(new Event(SESSION_EXPIRED))
    }
    throw new ApiError(body?.code ?? 50001, body?.message || `请求失败（${body?.code ?? 'unknown'}）`)
  }
  return body.data
}

export interface AuthCredentials {
  account: string
  password: string
}

export interface RegisterInput extends AuthCredentials {
  name?: string
  role: 'buyer' | 'supplier'
  detail?: string
}

export interface DemandInput {
  product: string
  components: Record<string, string>
  quantity: number
  deliveryAddress: string
  budget: number
  deadline: string
}

export interface SupplyInput {
  category: string
  specs: string
  origin: string
  price: number
  moq: number
  stock: number
  leadTime: number
}

export interface ZhihuReference {
  title: string
  author: string
  excerpt: string
  url: string
}

export interface ConnectionInput {
  demandId: string
  supplyIds: string[]
  unitPrices?: Record<string, number>
  quantities?: Record<string, number>
  skippedCategories: string[]
}

export interface MessagePage {
  messages: Message[]
  nextAfter: number
}

export const api = {
  // 鉴权
  me: () => request<User>('/auth/me'),
  login: (credentials: AuthCredentials) =>
    request<User>('/auth/login', { method: 'POST', body: JSON.stringify(credentials) }),
  register: (payload: RegisterInput) =>
    request<User>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  logout: () => request<null>('/auth/logout', { method: 'POST' }),

  // 需求
  listDemands: () => request<Demand[]>('/demands'),
  getDemand: (id: string) => request<Demand>(`/demands/${id}`),
  createDemand: (payload: DemandInput) =>
    request<Demand>('/demands', { method: 'POST', body: JSON.stringify(payload) }),

  updateDemand: (id: string, payload: DemandInput) =>
    request<Demand>(`/demands/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),

  // 供给
  listSupplies: (mine = false) => request<Supply[]>(mine ? '/supplies?mine=1' : '/supplies'),
  priceHistory: (id: string) => request<Array<{ at: string; price: number }>>(`/supplies/${encodeURIComponent(id)}/prices`),
  createSupply: (payload: SupplyInput) =>
    request<Supply>('/supplies', { method: 'POST', body: JSON.stringify(payload) }),
  updateSupply: (id: string, payload: Partial<SupplyInput>) =>
    request<Supply>(`/supplies/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteSupply: (id: string) => request<Supply>(`/supplies/${id}`, { method: 'DELETE' }),

  zhihuReferences: (query: string) => request<{ status: 'live' | 'unconfigured'; sources: ZhihuReference[] }>(
    '/references/zhihu?q=' + encodeURIComponent(query),
  ),

  factories: () => request<{ capabilities: Capability[] }>('/factories'),
  suggestBrief: (text: string) => request<{
    status: 'deepseek' | 'unconfigured' | 'unavailable'
    brief: FactoryInquiry['brief'] | null
  }>('/sourcing-assistant', { method: 'POST', body: JSON.stringify({ text }) }),
  analyzeFactories: (payload: { brief: FactoryInquiry['brief']; industry: string; demo: boolean; useAI: boolean }) =>
    request<FactoryAnalysis>('/sourcing-assistant/analyze', { method: 'POST', body: JSON.stringify(payload) }),
  factoryInquiries: () => request<FactoryInquiry[]>('/factory-inquiries'),
  sendFactoryInquiries: (payload: { projectKey: string; capabilityIds: string[]; brief: FactoryInquiry['brief'] }) =>
    request<FactoryInquiry[]>('/factory-inquiries', { method: 'POST', body: JSON.stringify(payload) }),
  replyToFactoryInquiry: (id: string, payload: FactoryQuote) => request<FactoryInquiry>(
    '/factory-inquiries/' + encodeURIComponent(id) + '/quotes', { method: 'POST', body: JSON.stringify(payload) },
  ),
  createFactoryOrder: (inquiryId: string) => request<FactoryOrder>(
    '/factory-inquiries/' + encodeURIComponent(inquiryId) + '/order', { method: 'POST' },
  ),
  factoryOrders: () => request<FactoryOrder[]>('/factory-orders'),
  payFactoryOrder: (id: string, method: string) => request<FactoryOrder>(
    '/factory-orders/' + encodeURIComponent(id) + '/pay',
    { method: 'POST', body: JSON.stringify({ method }) },
  ),

  // 匹配
  matchDemand: (id: string) => request<MatchResult>(`/match/${id}`),

  // 意向单
  listConnections: () => request<Connection[]>('/connections'),
  getConnection: (id: string) => request<Connection>(`/connections/${id}`),
  createConnection: (payload: ConnectionInput) =>
    request<Connection>('/connections', { method: 'POST', body: JSON.stringify(payload) }),
  payConnection: (id: string, method: string) =>
    request<Connection>(`/connections/${id}/pay`, {
      method: 'POST',
      body: JSON.stringify({ method }),
    }),

  // 私信
  listConversations: () => request<Conversation[]>('/conversations'),
  listMessages: (conversationId: string, after = 0, limit = 50) =>
    request<MessagePage>(
      `/conversations/${conversationId}/messages?after=${after}&limit=${limit}`,
    ),
  sendMessage: (conversationId: string, text: string) =>
    request<Message>(`/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  markRead: (conversationId: string, through?: number) =>
    request<{ conversationId: string; lastReadSeq: number; unreadCount: number }>(
      `/conversations/${conversationId}/read${through === undefined ? '' : `?through=${through}`}`,
      { method: 'POST' },
    ),
}
