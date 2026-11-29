import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api } from './client'

function stubFetch(payload: unknown) {
  const mock = vi.fn().mockResolvedValue({ status: 200, json: async () => payload })
  vi.stubGlobal('fetch', mock)
  return mock
}

function envelope<T>(data: T, code = 0, message = 'ok') {
  return { code, message, requestId: '0123abcd', data }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('api client envelope handling', () => {
  it('unwraps successful responses', async () => {
    stubFetch(envelope({ id: 'jia', role: 'buyer' }))
    await expect(api.me()).resolves.toEqual({ id: 'jia', role: 'buyer' })
  })

  it('throws ApiError with the business code', async () => {
    stubFetch(envelope(null, 40101, 'invalid account or password'))
    const error = await api.me().catch((err: unknown) => err)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).code).toBe(40101)
    expect((error as ApiError).message).toBe('invalid account or password')
  })
})

describe('api client request shape', () => {
  it('sends cookies and hits the versioned base path', async () => {
    const mock = stubFetch(envelope([]))
    await api.listDemands()
    const [url, init] = mock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/demands')
    expect(init.credentials).toBe('include')
  })

  it('updates the existing demand without posting a new one', async () => {
    const mock = stubFetch(envelope({ id: 'D1' }))
    const fields = { product: '主机', quantity: 100, budget: 50000, components: { CPU: 'LGA1700' }, deliveryAddress: '柏林', deadline: '' }
    await api.updateDemand('D1', fields)
    expect(mock.mock.calls[0][0]).toBe('/api/v1/demands/D1')
    expect(mock.mock.calls[0][1].method).toBe('PUT')
    expect(JSON.parse(mock.mock.calls[0][1].body)).toEqual(fields)
  })

  it('loads only the supplier’s own listings for management', async () => {
    const mock = stubFetch(envelope([]))
    await api.listSupplies(true)
    expect(mock.mock.calls[0][0]).toBe('/api/v1/supplies?mine=1')
  })

  it('serializes login credentials as JSON', async () => {
    const mock = stubFetch(envelope({ id: 'jia' }))
    await api.login({ account: 'jia', password: '123456' })
    const [url, init] = mock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/auth/login')
    expect(init.method).toBe('POST')
    expect(JSON.parse(String(init.body))).toEqual({ account: 'jia', password: '123456' })
  })

  it('sends connection payloads with skipped categories', async () => {
    const mock = stubFetch(envelope({ id: 'C1' }))
    await api.createConnection({
      demandId: 'D001',
      supplyIds: ['S001', 'S002'],
      quantities: { S001: 100, S002: 100 },
      skippedCategories: ['电源'],
    })
    const [, init] = mock.mock.calls[0] as [string, RequestInit]
    expect(JSON.parse(String(init.body))).toEqual({
      demandId: 'D001',
      supplyIds: ['S001', 'S002'],
      quantities: { S001: 100, S002: 100 },
      skippedCategories: ['电源'],
    })
  })

  it('builds incremental message queries with after/limit', async () => {
    const mock = stubFetch(envelope({ messages: [], nextAfter: 3 }))
    await api.listMessages('CV1', 3, 20)
    const [url] = mock.mock.calls[0] as [string]
    expect(url).toBe('/api/v1/conversations/CV1/messages?after=3&limit=20')
  })

  it('wraps network failures into ApiError 50001', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed to fetch')))
    const error = await api.me().catch((err: unknown) => err)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).code).toBe(50001)
  })
})
