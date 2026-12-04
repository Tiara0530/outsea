export type FactoryRole = 'oem' | 'manufacturer' | 'manufacturing_service' | 'distributor'

export interface Brief {
  product: string
  market: string
  role: FactoryRole | ''
  batchQty: number | null
  unit: string
  sampleQty: number | null
  sampleDate: string
  batchDate: string
  requirements: string
}

export interface Capability {
  id: string
  name: string
  industry: string
  products: string[]
  processes: string[]
  role: FactoryRole
  unit: string
  moq: number | null
  sampleDays: number | null
  capacity: string | null
  source: string
  sourceUrl: string | null
  sourceDate: string | null
  demo: boolean
  catalogVersion: string
  canInquire: boolean
}

export interface FactoryAnalysis {
  mode: 'deepseek' | 'rules'
  candidates: Array<{ id: string; name: string; matchedProducts: string[]; matchedProcesses: string[]; gaps: string[] }>
}

export interface FactoryQuote {
  revision: number
  currency: string
  unitPrice: number | null
  sampleFee: number | null
  toolingFee: number | null
  leadDays: number | null
  terms: string
}

export interface FactoryOrder {
  id: string
  inquiryId: string
  projectKey: string
  factory: Capability
  buyerId: string
  supplierId: string
  brief: FactoryInquiry['brief']
  quote: FactoryQuote & { at: string }
  currency: string
  unitPrice: number | null
  batchQty: number
  subtotal: number | null
  sampleFee: number | null
  toolingFee: number | null
  total: number | null
  status: 'created' | 'paid'
  createdAt: string
  paidAt: string | null
  paymentMethod: string | null
  txnNo: string | null
}

export interface FactoryInquiry {
  id: string
  projectKey: string
  factory: Capability
  brief: Omit<Brief, 'role' | 'sampleDate' | 'batchDate'> & {
    role: FactoryRole
    sampleDate: string | null
    batchDate: string | null
  }
  status: 'sent' | 'replied'
  revision: number
  quotes: Array<FactoryQuote & { at: string }>
}
